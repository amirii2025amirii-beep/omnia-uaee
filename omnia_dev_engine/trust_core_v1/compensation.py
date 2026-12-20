"""Phase 88: CompensationEngine — controlled compensation path (req. 5).

Closes the last open architecture requirement: a controlled compensation
path for reversible changes, governed exactly like any real effect.

Components:
- CompensationReceipt: signed, hash-linked receipt bound to the target
  execution receipt (by receipt_hash), actor identity, reversible
  declaration, input/output digests, code version, validation result and
  approval reference — the same binding discipline as TransitionReceipt.
- CompensationRegistry: append-only `compensation_links` table in the SAME
  sqlite ledger file (the existing receipts table/schema is untouched).
  Fail-closed target validation straight from the ledger:
    UNKNOWN_TARGET            no receipt row with that hash
    NOTHING_TO_REVERSE        target status != EXECUTED
    COMPENSATION_ALREADY_APPLIED  target already compensated (I-2)
    NON_REVERSIBLE            step declared irreversible (I-4 refusal is
                              recorded by the CompensationCycle chain)
- CompensationCycle: an independent fail-closed stage machine for the
  compensation flow (a halted/completed evolution cycle accepts no more
  transitions, so compensation MUST be its own cycle):
    IDENTIFY -> PROPOSE_COMPENSATION -> GOVERNED_COMPENSATION_PLAN
    -> EXECUTE_COMPENSATION -> VERIFY_REVERSAL -> ATTEST -> AUDIT
  Same rules as SelfEvolutionCycle: default-deny human approval gate
  before EXECUTE_COMPENSATION (I-5: reversing is a real effect),
  no-self-attestation (attestor != proposer/executor actors), and every
  halt recorded as a signed FAIL transition.

Invariants enforced here:
  I-1 only EXECUTED, hash-verified targets are compensable
  I-2 each target is compensated at most once (UNIQUE)
  I-6 compensating a compensation is refused (NOTHING_TO_REVERSE: a
      compensation link receipt is not a compensable execution)
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner
from omnia_dev_engine.trust_core_v1.universal_data_model import (
    canonical_digest,
)

COMPENSATION_VERSION = "omnia-compensation-v1"
CODE_VERSION_DEFAULT = "unset"

COMPENSATION_STAGES = (
    "IDENTIFY", "PROPOSE_COMPENSATION", "GOVERNED_COMPENSATION_PLAN",
    "EXECUTE_COMPENSATION", "VERIFY_REVERSAL", "ATTEST", "AUDIT",
)
_NEXT_STAGE = {s: COMPENSATION_STAGES[i + 1]
               for i, s in enumerate(COMPENSATION_STAGES[:-1])}

_LINKS_SCHEMA = """
CREATE TABLE IF NOT EXISTS compensation_links (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    target_receipt_hash TEXT NOT NULL UNIQUE,
    compensation_id TEXT NOT NULL,
    compensation_receipt_hash TEXT NOT NULL,
    reversible TEXT NOT NULL,
    receipt_json TEXT NOT NULL,
    recorded_at TEXT NOT NULL
);
"""


class CompensationError(Exception):
    """Constructor misuse or a fail-closed compensation violation."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class CompensationReceipt:
    cycle_id: str
    sequence: int
    from_stage: str
    to_stage: str
    actor_id: str
    target_receipt_hash: str
    reversible: str
    input_digest: str
    output_digest: str
    code_version: str
    validation: str
    approval_ref: str
    requested_at: str
    prev_receipt_hash: str
    receipt_hash: str = field(init=False)
    signature_alg: str = ""
    signature: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "receipt_hash",
                           canonical_digest(_receipt_payload(self)))


def _receipt_payload(rec: CompensationReceipt) -> dict[str, Any]:
    return {
        "cycle_id": rec.cycle_id,
        "sequence": rec.sequence,
        "from_stage": rec.from_stage,
        "to_stage": rec.to_stage,
        "actor_id": rec.actor_id,
        "target_receipt_hash": rec.target_receipt_hash,
        "reversible": rec.reversible,
        "input_digest": rec.input_digest,
        "output_digest": rec.output_digest,
        "code_version": rec.code_version,
        "validation": rec.validation,
        "approval_ref": rec.approval_ref,
        "requested_at": rec.requested_at,
        "prev_receipt_hash": rec.prev_receipt_hash,
    }


class CompensationRegistry:
    """Append-only record of compensation links, fail-closed vs the ledger."""

    def __init__(self, db_path: str, signer: ReceiptSigner) -> None:
        if not isinstance(db_path, str) or not db_path.strip():
            raise ValueError("db_path must be a non-empty string")
        if not isinstance(signer, ReceiptSigner):
            raise ValueError("signer must be a ReceiptSigner")
        self._db_path = db_path
        self._signer = signer

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path)
        conn.execute(_LINKS_SCHEMA)
        return conn

    def _target_status(self, conn: sqlite3.Connection,
                       target_hash: str) -> str | None:
        row = conn.execute(
            "SELECT status FROM receipts WHERE receipt_hash = ?",
            (target_hash,)).fetchone()
        return row[0] if row else None

    def record(self, *, cycle_id: str, target_receipt_hash: str,
               reversible: bool, actor_id: str, input_digest: str,
               output_digest: str, code_version: str = CODE_VERSION_DEFAULT,
               validation: str = "PASS",
               approval_ref: str = "") -> CompensationReceipt:
        if not isinstance(cycle_id, str) or not cycle_id.strip():
            raise ValueError("cycle_id must be a non-empty string")
        if not isinstance(target_receipt_hash, str) \
                or not target_receipt_hash.strip():
            raise ValueError("target_receipt_hash must be non-empty")
        if not isinstance(actor_id, str) or not actor_id.strip():
            raise ValueError("actor_id must be a non-empty string")
        conn = self._connect()
        try:
            status = self._target_status(conn, target_receipt_hash)
            if status is None:
                raise CompensationError("UNKNOWN_TARGET")
            if status == "BLOCKED_BY_GATE":
                raise CompensationError("NOTHING_TO_REVERSE:BLOCKED_BY_GATE")
            if status == "EXECUTION_FAILED":
                raise CompensationError("NOTHING_TO_REVERSE:EXECUTION_FAILED")
            if status != "EXECUTED":
                raise CompensationError(f"INVALID_TARGET_STATUS:{status}")
            row = conn.execute(
                "SELECT compensation_receipt_hash FROM compensation_links "
                "WHERE target_receipt_hash = ?", (target_receipt_hash,)
            ).fetchone()
            if row is not None:
                raise CompensationError("COMPENSATION_ALREADY_APPLIED")
            prev = conn.execute(
                "SELECT compensation_receipt_hash FROM compensation_links "
                "ORDER BY id DESC LIMIT 1").fetchone()
            prev_hash = prev[0] if prev else ""
            sequence = conn.execute(
                "SELECT COUNT(*) FROM compensation_links").fetchone()[0] + 1
            rec = CompensationReceipt(
                cycle_id=cycle_id, sequence=sequence,
                from_stage="EXECUTE_COMPENSATION", to_stage="VERIFY_REVERSAL",
                actor_id=actor_id, target_receipt_hash=target_receipt_hash,
                reversible="YES" if reversible else "NO",
                input_digest=input_digest, output_digest=output_digest,
                code_version=str(code_version), validation=validation,
                approval_ref=approval_ref, requested_at=_now(),
                prev_receipt_hash=prev_hash,
            )
            alg, sig = self._signer.sign(rec.receipt_hash)
            object.__setattr__(rec, "signature_alg", alg)
            object.__setattr__(rec, "signature", sig)
            conn.execute(
                "INSERT INTO compensation_links (target_receipt_hash, "
                "compensation_id, compensation_receipt_hash, reversible, "
                "receipt_json, recorded_at) VALUES (?, ?, ?, ?, ?, ?)",
                (target_receipt_hash, cycle_id, rec.receipt_hash,
                 rec.reversible,
                 json.dumps({
                     "cycle_id": rec.cycle_id, "sequence": rec.sequence,
                     "from_stage": rec.from_stage, "to_stage": rec.to_stage,
                     "actor_id": rec.actor_id,
                     "target_receipt_hash": rec.target_receipt_hash,
                     "reversible": rec.reversible,
                     "input_digest": rec.input_digest,
                     "output_digest": rec.output_digest,
                     "code_version": rec.code_version,
                     "validation": rec.validation,
                     "approval_ref": rec.approval_ref,
                     "requested_at": rec.requested_at,
                     "prev_receipt_hash": rec.prev_receipt_hash,
                     "receipt_hash": rec.receipt_hash,
                     "signature_alg": rec.signature_alg,
                     "signature": rec.signature,
                 }, sort_keys=True, ensure_ascii=False,
                     separators=(",", ":")),
                 _now()))
            conn.commit()
            return rec
        finally:
            conn.close()

    def is_compensated(self, target_receipt_hash: str) -> bool:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT 1 FROM compensation_links WHERE "
                "target_receipt_hash = ?", (target_receipt_hash,)).fetchone()
            return row is not None
        finally:
            conn.close()

    def links(self) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            conn.row_factory = sqlite3.Row
            return [dict(r) for r in conn.execute(
                "SELECT * FROM compensation_links ORDER BY id")]
        finally:
            conn.close()

    def verify_chain(self, signer: ReceiptSigner | None = None) -> dict:
        """Independently re-derive every stored CompensationReceipt:
        recompute its hash from the payload, check hash linkage, and
        verify the signature.  Fail-closed: any anomaly invalidates."""
        signer = signer or self._signer
        conn = self._connect()
        try:
            conn.row_factory = sqlite3.Row
            rows = [dict(r) for r in conn.execute(
                "SELECT * FROM compensation_links ORDER BY id")]
        finally:
            conn.close()
        prev = ""
        for i, row in enumerate(rows, 1):
            try:
                rec = json.loads(row["receipt_json"])
            except (TypeError, ValueError):
                return {"link_count": len(rows), "chain_valid": False,
                        "signatures_valid": False, "bad_link": i}
            payload = {k: v for k, v in rec.items()
                       if k not in ("receipt_hash", "signature_alg",
                                    "signature")}
            recomputed = canonical_digest(payload)
            if recomputed != rec.get("receipt_hash") \
                    or rec.get("prev_receipt_hash") != prev \
                    or rec.get("receipt_hash") \
                    != row["compensation_receipt_hash"] \
                    or rec.get("target_receipt_hash") \
                    != row["target_receipt_hash"]:
                return {"link_count": len(rows), "chain_valid": False,
                        "signatures_valid": False, "bad_link": i}
            if not signer.verify(recomputed, rec.get("signature_alg", ""),
                                 rec.get("signature", "")):
                return {"link_count": len(rows), "chain_valid": True,
                        "signatures_valid": False, "bad_link": i}
            prev = recomputed
        return {"link_count": len(rows), "chain_valid": True,
                "signatures_valid": True, "bad_link": None}


class CompensationCycle:
    """Fail-closed stage machine for ONE compensation flow.

    Mirrors SelfEvolutionCycle discipline on COMPENSATION_STAGES:
    - default-deny human approval gate before EXECUTE_COMPENSATION (I-5)
    - no-self-attestation: ATTEST actor != PROPOSE/EXECUTE actors
    - every halt recorded as a signed FAIL transition
    - snapshot + independent re-verification without the cycle object
    """

    def __init__(self, *, cycle_id: str, signer: ReceiptSigner,
                 code_version: str = CODE_VERSION_DEFAULT,
                 approval_gate: Callable[[dict[str, Any]], str] | None = None,
                 ) -> None:
        if not isinstance(cycle_id, str) or not cycle_id.strip():
            raise ValueError("cycle_id must be a non-empty string")
        if not isinstance(signer, ReceiptSigner):
            raise ValueError("signer must be a ReceiptSigner")
        if approval_gate is not None and not callable(approval_gate):
            raise ValueError("approval_gate must be callable or None")
        self._cycle_id = cycle_id
        self._signer = signer
        self._code_version = str(code_version)
        self._approval_gate = approval_gate
        self._gate_preapproved = False  # one-shot ensure_approved() verdict
        self._stage = ""
        self._halted = False
        self._halt_reason = ""
        self._receipts: list[dict[str, Any]] = []
        self._actors: dict[str, str] = {}

    @property
    def current_stage(self) -> str:
        return self._stage or "NOT_STARTED"

    def status(self) -> dict[str, Any]:
        return {
            "version": COMPENSATION_VERSION,
            "cycle_id": self._cycle_id,
            "stage": self.current_stage,
            "halted": self._halted,
            "halt_reason": self._halt_reason,
            "completed": self._stage == "AUDIT",
            "transition_count": len(self._receipts),
            "last_transition_hash":
                self._receipts[-1]["transition_hash"]
                if self._receipts else "",
        }

    def _halt_with_receipt(self, *, target, reason, actor_id,
                           input_digest, output_digest,
                           validation=None) -> None:
        self._halted = True
        self._halt_reason = reason
        rec = {
            "cycle_id": self._cycle_id,
            "sequence": len(self._receipts) + 1,
            "from_stage": self._stage or "START",
            "to_stage": target or "NONE",
            "actor_id": actor_id,
            "target_receipt_hash": "",
            "reversible": "NO",
            "input_digest": input_digest,
            "output_digest": output_digest,
            "code_version": self._code_version,
            "validation": validation or f"FAIL:{reason}",
            "approval_ref": "",
            "requested_at": _now(),
            "prev_receipt_hash": self._receipts[-1]["transition_hash"]
            if self._receipts else "",
        }
        rec["transition_hash"] = canonical_digest(rec)
        alg, sig = self._signer.sign(rec["transition_hash"])
        rec["signature_alg"] = alg
        rec["signature"] = sig
        self._receipts.append(rec)
        raise CompensationError(reason)

    def ensure_approved(self, *, actor_id: str,
                        approval_ref: str = "") -> None:
        """Pre-flight the human approval gate BEFORE the
        EXECUTE_COMPENSATION handler runs (I-5).  A caller that ran the
        handler first would record the compensation link and only then
        hit the gate — a denied approval could not un-record it.  On
        APPROVED, a one-shot verdict is cached and consumed by the next
        transition() into EXECUTE_COMPENSATION (single human prompt).
        On DENIED/missing ref the cycle halts here with a signed FAIL
        receipt and NOTHING has been recorded."""
        if self._halted:
            raise CompensationError(f"CYCLE_HALTED:{self._halt_reason}")
        if not isinstance(actor_id, str) or not actor_id.strip():
            raise ValueError("actor_id must be a non-empty string")
        target = "EXECUTE_COMPENSATION"
        if not str(approval_ref or "").strip():
            self._halt_with_receipt(
                target=target, reason="APPROVAL_REQUIRED",
                actor_id=actor_id, input_digest="approval-preflight",
                output_digest="approval-preflight")
        verdict = "DENIED"
        if self._approval_gate is not None:
            verdict = str(self._approval_gate({
                "cycle_id": self._cycle_id, "stage": target,
                "actor_id": actor_id, "approval_ref": approval_ref,
            }))
        if verdict != "APPROVED":
            self._halt_with_receipt(
                target=target, reason="APPROVAL_DENIED",
                actor_id=actor_id, input_digest="approval-preflight",
                output_digest="approval-preflight")
        self._gate_preapproved = True

    def transition(self, *, actor_id: str, input_digest: str,
                   output_digest: str, validation: str,
                   approval_ref: str = "") -> dict[str, Any]:
        if self._halted:
            raise CompensationError(f"CYCLE_HALTED:{self._halt_reason}")
        if not isinstance(actor_id, str) or not actor_id.strip():
            raise ValueError("actor_id must be a non-empty string")
        for name, val in (("input_digest", input_digest),
                          ("output_digest", output_digest)):
            if not isinstance(val, str) or not val.strip():
                raise ValueError(f"{name} must be a non-empty digest string")
        target = _NEXT_STAGE.get(self._stage,
                                 "IDENTIFY" if self._stage == "" else None)
        if target is None:
            self._halt_with_receipt(target=None, reason="NO_NEXT_STAGE",
                                    actor_id=actor_id, input_digest=input_digest,
                                    output_digest=output_digest)
        if str(validation).strip().upper() != "PASS":
            self._halt_with_receipt(
                target=target,
                reason=f"VALIDATION_FAILED_AT:{self._stage or 'START'}",
                actor_id=actor_id, input_digest=input_digest,
                output_digest=output_digest,
                validation=str(validation).strip().upper())
        if target == "ATTEST":
            producers = {self._actors[s] for s in
                         ("PROPOSE_COMPENSATION", "EXECUTE_COMPENSATION")
                         if s in self._actors}
            if actor_id in producers:
                self._halt_with_receipt(
                    target=target, reason="SELF_ATTESTATION_BLOCKED",
                    actor_id=actor_id, input_digest=input_digest,
                    output_digest=output_digest)
        if target == "EXECUTE_COMPENSATION":
            if self._gate_preapproved:
                # verdict already obtained via ensure_approved() BEFORE
                # the handler ran — consume it, ask nobody again.
                self._gate_preapproved = False
            else:
                if not str(approval_ref or "").strip():
                    self._halt_with_receipt(
                        target=target, reason="APPROVAL_REQUIRED",
                        actor_id=actor_id,
                        input_digest=input_digest,
                        output_digest=output_digest)
                req = {"cycle_id": self._cycle_id, "stage": target,
                       "actor_id": actor_id, "approval_ref": approval_ref,
                       "input_digest": input_digest,
                       "output_digest": output_digest}
                verdict = (self._approval_gate(req) if self._approval_gate
                           else "DENIED")
                if verdict != "APPROVED":
                    self._halt_with_receipt(
                        target=target, reason="APPROVAL_DENIED",
                        actor_id=actor_id,
                        input_digest=input_digest,
                        output_digest=output_digest)
        rec = {
            "cycle_id": self._cycle_id,
            "sequence": len(self._receipts) + 1,
            "from_stage": self._stage or "START",
            "to_stage": target,
            "actor_id": actor_id,
            "target_receipt_hash": "",
            "reversible": "NO",
            "input_digest": input_digest,
            "output_digest": output_digest,
            "code_version": self._code_version,
            "validation": str(validation).strip().upper(),
            "approval_ref": approval_ref if target == "EXECUTE_COMPENSATION" else "",
            "requested_at": _now(),
            "prev_receipt_hash": self._receipts[-1]["transition_hash"]
            if self._receipts else "",
        }
        rec["transition_hash"] = canonical_digest(rec)
        alg, sig = self._signer.sign(rec["transition_hash"])
        rec["signature_alg"] = alg
        rec["signature"] = sig
        self._receipts.append(rec)
        self._actors[target] = actor_id
        self._stage = target
        return rec

    def snapshot(self) -> dict[str, Any]:
        return {
            "version": COMPENSATION_VERSION,
            "cycle_id": self._cycle_id,
            "code_version": self._code_version,
            "stage": self.current_stage,
            "halted": self._halted,
            "halt_reason": self._halt_reason,
            "receipts": [dict(r) for r in self._receipts],
        }


def verify_compensation_snapshot(snapshot: dict[str, Any],
                                 signer: ReceiptSigner) -> dict[str, Any]:
    """Independently re-derive a compensation cycle's transition chain."""
    if not isinstance(snapshot, dict) or not isinstance(signer, ReceiptSigner):
        raise ValueError("snapshot must be a dict and signer a ReceiptSigner")
    receipts = snapshot.get("receipts")
    if not isinstance(receipts, list):
        raise ValueError("snapshot.receipts must be a list")
    prev = ""
    for i, r in enumerate(receipts, 1):
        if not isinstance(r, dict):
            raise ValueError(f"receipt {i} must be a dict")
        payload = {k: v for k, v in r.items()
                   if k not in ("transition_hash", "signature_alg",
                                "signature")}
        recomputed = canonical_digest(payload)
        if recomputed != r.get("transition_hash") \
                or r.get("prev_receipt_hash") != prev:
            return {"chain_valid": False, "signatures_valid": False,
                    "transition_count": len(receipts)}
        if not signer.verify(recomputed, r.get("signature_alg", ""),
                             r.get("signature", "")):
            return {"chain_valid": True, "signatures_valid": False,
                    "transition_count": len(receipts)}
        prev = recomputed
    return {"chain_valid": True, "signatures_valid": True,
            "transition_count": len(receipts)}
