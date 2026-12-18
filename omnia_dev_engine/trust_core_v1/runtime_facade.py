from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from omnia_dev_engine.trust_core_v1.authorization_gate import AuthorizationGate
from omnia_dev_engine.trust_core_v1.execution_broker import ExecutionBroker, ExecutionReceipt
from omnia_dev_engine.trust_core_v1.ledger_store import SQLiteLedger
from omnia_dev_engine.trust_core_v1.universal_data_model import Authorization, canonical_digest
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyEngine, PolicyRule
from omnia_dev_engine.trust_core_v1.policy_persistence import PolicyFileStore
from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner


class GovernedRuntime:
    """Single entry point wiring policy -> gate -> broker -> signer -> ledger."""

    def __init__(
        self,
        *,
        db_path: str | Path = ":memory:",
        signing_key: bytes | None = None,
        policy_path: str | Path | None = None,
    ) -> None:
        self.policy_engine = PolicyEngine()
        self._policy_store = PolicyFileStore(policy_path) if policy_path is not None else None
        if self._policy_store is not None and self._policy_store.exists():
            self._policy_store.load(self.policy_engine)
        self.signer = ReceiptSigner() if signing_key is None else ReceiptSigner(key=signing_key)
        self.auth_gate = AuthorizationGate(policy_engine=self.policy_engine)
        self.broker = ExecutionBroker(auth_gate=self.auth_gate, signer=self.signer)
        self.ledger = SQLiteLedger(db_path)
        self.chain_rehydrated = True
        try:
            self.broker.rehydrate_chain(self.ledger.load_receipts(), signer=self.signer)
        except ValueError:
            self.chain_rehydrated = False

    def add_rule(self, rule: PolicyRule) -> PolicyRule:
        added = self.policy_engine.add_rule(rule)
        if self._policy_store is not None:
            self._policy_store.save(self.policy_engine)
        return added

    def register_executor(self, executor_kind: str, handler: Callable[[dict[str, Any]], dict[str, Any]]) -> None:
        self.broker.register_executor(executor_kind, handler)

    def execute(
        self,
        *,
        execution_id: str,
        subject_id: str,
        action_type: str,
        scope: str,
        risk_level: str,
        executor_kind: str,
        arguments: dict[str, Any],
    ) -> ExecutionReceipt:
        if not getattr(self, "chain_rehydrated", True):
            raise RuntimeError("PERSISTED_CHAIN_BROKEN")
        ts = datetime.now(timezone.utc).isoformat()
        auth_id = f"auth-{execution_id}"
        try:
            auth = self.auth_gate.get_authorization(auth_id)
        except KeyError:
            auth = self.auth_gate.request_authorization(
                authorization_id=auth_id,
                action_id=execution_id,
                subject_id=subject_id,
                action_type=action_type,
                scope=scope,
                risk_level=risk_level,
                requested_at=ts,
            )
        for prior in self.ledger.load_receipts():
            if prior.execution_id == execution_id and prior.status == "EXECUTED":
                replay = ExecutionReceipt(
                    execution_id=execution_id,
                    authorization_id=auth.authorization_id,
                    executor_kind=executor_kind,
                    status="BLOCKED_BY_GATE",
                    requested_at=ts,
                    input_digest=canonical_digest(arguments),
                    error_note="DUPLICATE_EXECUTION_ID",
                    prev_receipt_hash=self._ledger_tail(),
                )
                self.ledger.append_receipt(replay)
                return replay
        rec = self.broker.execute(
            execution_id=execution_id,
            authorization_id=auth.authorization_id,
            executor_kind=executor_kind,
            arguments=arguments,
            requested_at=ts,
        )
        self.ledger.append_receipt(rec)
        return rec

    def _ledger_tail(self) -> str:
        recs = self.ledger.load_receipts()
        return recs[-1].receipt_hash if recs else ""

    def _find_executed(self, execution_id: str) -> ExecutionReceipt | None:
        for rec in self.ledger.load_receipts():
            if rec.execution_id == execution_id and rec.status == "EXECUTED":
                return rec
        return None

    def approve(
        self,
        execution_id: str,
        approver_id: str,
        note: str = "HUMAN_APPROVED",
    ) -> Authorization:
        return self.auth_gate.approve_pending(
            authorization_id=f"auth-{execution_id}",
            approver_id=approver_id,
            approved_at=datetime.now(timezone.utc).isoformat(),
            note=note,
        )

    def audit(self) -> dict[str, Any]:
        try:
            recs = self.ledger.load_receipts()
        except ValueError:
            return {
                "receipt_count": None,
                "chain_valid": False,
                "signatures_valid": False,
                "ledger_readable": False,
            }
        chain_valid = True
        prev = ""
        for rec in recs:
            if rec.prev_receipt_hash != prev:
                chain_valid = False
                break
            prev = rec.receipt_hash
        signatures_valid = all(
            self.signer.verify(rec.receipt_hash, rec.signature_alg, rec.signature)
            for rec in recs
        )
        return {
            "receipt_count": len(recs),
            "chain_valid": chain_valid,
            "signatures_valid": signatures_valid,
            "ledger_readable": True,
        }

    def receipts(self) -> tuple[ExecutionReceipt, ...]:
        return self.ledger.load_receipts()

    def close(self) -> None:
        self.ledger.close()
