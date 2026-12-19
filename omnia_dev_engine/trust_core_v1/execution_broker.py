from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

from omnia_dev_engine.trust_core_v1.authorization_gate import AuthorizationGate
from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner
from omnia_dev_engine.trust_core_v1.universal_data_model import (
    _require_non_empty,
    _require_timestamp,
    canonical_digest,
)

ALLOWED_EXECUTOR_KINDS: tuple[str, ...] = ("SIMULATED", "EVALUATION", "LOCAL_CMD", "MCP_CALL", "HTTP", "EVIDENCE", "MEMORY", "AGENT", "TASK")
ALLOWED_EXECUTION_STATUSES: tuple[str, ...] = ("EXECUTED", "BLOCKED_BY_GATE", "EXECUTION_FAILED")

ExecutorHandler = Callable[[dict[str, Any]], dict[str, Any]]


@dataclass(frozen=True)
class ExecutionReceipt:
    execution_id: str
    authorization_id: str
    executor_kind: str
    status: str
    requested_at: str
    executed_at: str | None = None
    input_digest: str = ""
    output_digest: str | None = None
    error_note: str | None = None
    prev_receipt_hash: str = ""
    receipt_hash: str = field(init=False)
    signature_alg: str = ""
    signature: str = ""

    def __post_init__(self) -> None:
        _require_non_empty(self.execution_id, "execution_id")
        _require_non_empty(self.authorization_id, "authorization_id")
        kind = self.executor_kind.strip().upper()
        if kind not in ALLOWED_EXECUTOR_KINDS:
            raise ValueError(f"Unsupported executor kind: {self.executor_kind}")
        object.__setattr__(self, "executor_kind", kind)
        if self.status not in ALLOWED_EXECUTION_STATUSES:
            raise ValueError(f"Invalid execution status: {self.status}")
        _require_timestamp(self.requested_at, "requested_at")
        _require_non_empty(self.input_digest, "input_digest")
        if self.status == "EXECUTED":
            if not self.executed_at:
                raise ValueError("EXECUTED receipt requires executed_at")
            _require_timestamp(self.executed_at, "executed_at")
            if not (self.output_digest or "").strip():
                raise ValueError("EXECUTED receipt requires output_digest")
        elif self.status in ("BLOCKED_BY_GATE", "EXECUTION_FAILED"):
            if not (self.error_note or "").strip():
                raise ValueError(f"{self.status} receipt requires error_note")
        payload = {
            "execution_id": self.execution_id,
            "authorization_id": self.authorization_id,
            "executor_kind": self.executor_kind,
            "status": self.status,
            "requested_at": self.requested_at,
            "executed_at": self.executed_at,
            "input_digest": self.input_digest,
            "output_digest": self.output_digest,
            "error_note": self.error_note,
            "prev_receipt_hash": self.prev_receipt_hash,
        }
        object.__setattr__(self, "receipt_hash", canonical_digest(payload))


@dataclass
class ExecutionBroker:
    """Single enforcement point: the only path from an authorization to real execution."""

    auth_gate: AuthorizationGate
    signer: ReceiptSigner | None = None
    _handlers: dict[str, ExecutorHandler] = field(default_factory=dict)
    _receipts: list[ExecutionReceipt] = field(default_factory=list)

    def register_executor(self, executor_kind: str, handler: ExecutorHandler) -> None:
        kind = executor_kind.strip().upper()
        if kind not in ALLOWED_EXECUTOR_KINDS:
            raise ValueError(f"Unsupported executor kind: {executor_kind}")
        if not callable(handler):
            raise ValueError("Executor handler must be callable")
        if kind in self._handlers:
            raise ValueError(f"Duplicate executor kind: {kind}")
        self._handlers[kind] = handler

    def rehydrate_chain(self, receipts: tuple[ExecutionReceipt, ...] | list[ExecutionReceipt], signer: object | None = None) -> None:
        if self._receipts:
            return
        prev = ""
        for rec in receipts:
            if rec.prev_receipt_hash != prev:
                raise ValueError("PERSISTED_CHAIN_BROKEN")
            if signer is not None:
                ok = bool(signer.verify(rec.receipt_hash, rec.signature_alg, rec.signature))
                if not ok:
                    raise ValueError("PERSISTED_SIGNATURE_INVALID")
            prev = rec.receipt_hash
        self._receipts.extend(receipts)

    def execute(
        self,
        *,
        execution_id: str,
        authorization_id: str,
        executor_kind: str,
        arguments: dict[str, Any],
        requested_at: str,
        simulated_output: dict[str, Any] | None = None,
    ) -> ExecutionReceipt:
        _require_non_empty(execution_id, "execution_id")
        _require_non_empty(authorization_id, "authorization_id")
        _require_timestamp(requested_at, "requested_at")
        if not isinstance(arguments, dict):
            raise ValueError("arguments must be a dict")
        input_digest = canonical_digest(arguments)
        kind = executor_kind.strip().upper()
        prev_hash = self._receipts[-1].receipt_hash if self._receipts else ""

        def append(rec: ExecutionReceipt) -> ExecutionReceipt:
            if self.signer is not None:
                alg, sig = self.signer.sign(rec.receipt_hash)
                object.__setattr__(rec, "signature_alg", alg)
                object.__setattr__(rec, "signature", sig)
            self._receipts.append(rec)
            return rec

        if not self.auth_gate.can_execute(authorization_id):
            auth = self.auth_gate.get_authorization(authorization_id)
            return append(ExecutionReceipt(
                execution_id=execution_id,
                authorization_id=authorization_id,
                executor_kind=kind,
                status="BLOCKED_BY_GATE",
                requested_at=requested_at,
                input_digest=input_digest,
                error_note=f"BLOCKED_BY_GATE:{auth.decision}",
                prev_receipt_hash=prev_hash,
            ))

        if kind not in self._handlers:
            return append(ExecutionReceipt(
                execution_id=execution_id,
                authorization_id=authorization_id,
                executor_kind=kind,
                status="BLOCKED_BY_GATE",
                requested_at=requested_at,
                input_digest=input_digest,
                error_note=f"NO_REGISTERED_EXECUTOR:{kind}",
                prev_receipt_hash=prev_hash,
            ))

        try:
            if kind in self._handlers:
                output = self._handlers[kind](dict(arguments))
            else:
                output = simulated_output if simulated_output is not None else {"status": "SIMULATED_NO_LIVE_EXEC"}
        except Exception as exc:
            return append(ExecutionReceipt(
                execution_id=execution_id,
                authorization_id=authorization_id,
                executor_kind=kind,
                status="EXECUTION_FAILED",
                requested_at=requested_at,
                input_digest=input_digest,
                error_note=f"EXECUTION_ERROR:{type(exc).__name__}:{exc}",
                prev_receipt_hash=prev_hash,
            ))

        return append(ExecutionReceipt(
            execution_id=execution_id,
            authorization_id=authorization_id,
            executor_kind=kind,
            status="EXECUTED",
            requested_at=requested_at,
            executed_at=datetime.now(timezone.utc).isoformat(),
            input_digest=input_digest,
            output_digest=canonical_digest(output),
            prev_receipt_hash=prev_hash,
        ))

    def receipts(self) -> tuple[ExecutionReceipt, ...]:
        return tuple(self._receipts)

    def signature_valid(self, rec: ExecutionReceipt) -> bool:
        if self.signer is None:
            return False
        return self.signer.verify(rec.receipt_hash, rec.signature_alg, rec.signature)

    def verify_chain(self) -> bool:
        prev = ""
        for rec in self._receipts:
            if rec.prev_receipt_hash != prev:
                return False
            prev = rec.receipt_hash
        return True
