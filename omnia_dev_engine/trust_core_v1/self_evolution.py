"""Phase 83 (part 1): SelfEvolutionCycle — governed self-evolution pipeline core.

Stages: DISCOVER -> PROPOSE -> GOVERNED_PLAN -> EXECUTE -> EVALUATE ->
ATTEST -> POST_DEPLOYMENT_AUDIT (completion).

Trust properties:
- Fail-closed: any invalid transition, denied approval, failed validation,
  or self-attestation attempt HALTS the cycle; a halted cycle accepts NO
  further transitions (every later call raises CYCLE_HALTED).
- Signed transition receipts: every transition is signed by the cycle
  signer over a canonical digest binding cycle_id, sequence, from/to
  stages, actor identity, input/output digests, code_version, validation
  verdict, approval reference, timestamp, and the previous transition
  hash — a hash-linked chain, independently verifiable by anyone with
  the signer key (snapshot + verify_snapshot, no cycle object needed).
- Human approval gate (default-deny): the transition INTO EXECUTE
  requires a non-empty approval_ref AND an approval callback that
  returns "APPROVED"; with no callback the gate DENIES.
- No self-attestation: the actor entering ATTEST must differ from the
  actors of PROPOSE and EXECUTE of this cycle.
- Post-deployment audit is a distinct stage, so the executing agent's
  own report is never the final word.
- Rollback is NOT decided here: EXECUTE/EVALUATE artifacts carry digests
  (input_digest/output_digest) that part 2 wires to controlled
  compensations; the receipts prove exactly what would need rollback.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner
from omnia_dev_engine.trust_core_v1.universal_data_model import canonical_digest

SELF_EVOLUTION_VERSION = "omnia-self-evolution-v1"
CODE_VERSION_DEFAULT = "unset"

STAGES = (
    "DISCOVER", "PROPOSE", "GOVERNED_PLAN", "EXECUTE",
    "EVALUATE", "ATTEST", "POST_DEPLOYMENT_AUDIT",
)
_NEXT_STAGE = {stage: STAGES[i + 1] for i, stage in enumerate(STAGES[:-1])}


class SelfEvolutionError(Exception):
    """Constructor misuse, or a transition attempt on a halted cycle."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _receipt_payload(rec: "TransitionReceipt") -> dict[str, Any]:
    return {
        "cycle_id": rec.cycle_id,
        "sequence": rec.sequence,
        "from_stage": rec.from_stage,
        "to_stage": rec.to_stage,
        "actor_id": rec.actor_id,
        "input_digest": rec.input_digest,
        "output_digest": rec.output_digest,
        "code_version": rec.code_version,
        "validation": rec.validation,
        "approval_ref": rec.approval_ref,
        "requested_at": rec.requested_at,
        "prev_transition_hash": rec.prev_transition_hash,
    }


@dataclass(frozen=True)
class TransitionReceipt:
    cycle_id: str
    sequence: int
    from_stage: str
    to_stage: str
    actor_id: str
    input_digest: str
    output_digest: str
    code_version: str
    validation: str
    approval_ref: str
    requested_at: str
    prev_transition_hash: str
    transition_hash: str = field(init=False)
    signature_alg: str = ""
    signature: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "transition_hash",
                           canonical_digest(_receipt_payload(self)))


class SelfEvolutionCycle:
    """One governed self-evolution cycle: a fail-closed stage machine."""

    def __init__(self, *, cycle_id: str, signer: ReceiptSigner,
                 code_version: str = CODE_VERSION_DEFAULT,
                 approval_gate: Callable[[dict[str, Any]], str] | None = None) -> None:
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
        self._stage = ""  # "" == not started
        self._halted = False
        self._halt_reason = ""
        self._receipts: list[TransitionReceipt] = []
        self._actors: dict[str, str] = {}  # stage -> actor that entered it

    @property
    def current_stage(self) -> str:
        return self._stage or "NOT_STARTED"

    def status(self) -> dict[str, Any]:
        return {
            "version": SELF_EVOLUTION_VERSION,
            "cycle_id": self._cycle_id,
            "stage": self.current_stage,
            "halted": self._halted,
            "halt_reason": self._halt_reason,
            "completed": self._stage == "POST_DEPLOYMENT_AUDIT",
            "transition_count": len(self._receipts),
            "last_transition_hash":
                self._receipts[-1].transition_hash if self._receipts else "",
        }

    def _halt(self, reason: str) -> None:
        self._halted = True
        self._halt_reason = reason

    def _halt_with_receipt(self, *, target, reason, actor_id,
                           input_digest, output_digest,
                           validation=None) -> None:
        """Record the FAILED transition in the signed chain, then halt."""
        self._halt(reason)
        rec = TransitionReceipt(
            cycle_id=self._cycle_id, sequence=len(self._receipts) + 1,
            from_stage=self._stage or "START", to_stage=target or "NONE",
            actor_id=actor_id, input_digest=input_digest,
            output_digest=output_digest, code_version=self._code_version,
            validation=validation or f"FAIL:{reason}",
            approval_ref="", requested_at=_now(),
            prev_transition_hash=self._receipts[-1].transition_hash
            if self._receipts else "",
        )
        alg, sig = self._signer.sign(rec.transition_hash)
        object.__setattr__(rec, "signature_alg", alg)
        object.__setattr__(rec, "signature", sig)
        self._receipts.append(rec)
        raise SelfEvolutionError(reason)

    def ensure_approved(self, *, actor_id: str,
                        approval_ref: str = "") -> None:
        """Pre-flight the human approval gate BEFORE the EXECUTE handler
        runs.  Without this, a caller that runs the handler first (the
        natural runner order, since the artifact digest must be bound
        into the transition) would produce a REAL effect and only then
        hit the gate — a denied approval could never un-execute it.
        On APPROVED, a one-shot verdict is cached and consumed by the
        next transition() into EXECUTE, so the human is asked exactly
        once.  On DENIED/missing ref the cycle halts here with a signed
        FAIL receipt and NO effect has occurred."""
        if self._halted:
            raise SelfEvolutionError(f"CYCLE_HALTED:{self._halt_reason}")
        if not isinstance(actor_id, str) or not actor_id.strip():
            raise ValueError("actor_id must be a non-empty string")
        if not str(approval_ref or "").strip():
            self._halt_with_receipt(
                target="EXECUTE", reason="APPROVAL_REQUIRED",
                actor_id=actor_id, input_digest="approval-preflight",
                output_digest="approval-preflight")
        verdict = "DENIED"
        if self._approval_gate is not None:
            verdict = str(self._approval_gate({
                "cycle_id": self._cycle_id, "stage": "EXECUTE",
                "actor_id": actor_id, "approval_ref": approval_ref,
            }))
        if verdict != "APPROVED":
            self._halt_with_receipt(
                target="EXECUTE", reason="APPROVAL_DENIED",
                actor_id=actor_id, input_digest="approval-preflight",
                output_digest="approval-preflight")
        self._gate_preapproved = True

    def transition(self, *, actor_id: str, input_digest: str,
                   output_digest: str, validation: str,
                   approval_ref: str = "") -> TransitionReceipt:
        if self._halted:
            raise SelfEvolutionError(f"CYCLE_HALTED:{self._halt_reason}")
        if not isinstance(actor_id, str) or not actor_id.strip():
            raise ValueError("actor_id must be a non-empty string")
        for name, val in (("input_digest", input_digest),
                          ("output_digest", output_digest)):
            if not isinstance(val, str) or not val.strip():
                raise ValueError(f"{name} must be a non-empty digest string")
        target = _NEXT_STAGE.get(self._stage, "DISCOVER" if self._stage == "" else None)
        if target is None:  # cycle already complete
            self._halt_with_receipt(
                target=None, reason="NO_NEXT_STAGE", actor_id=actor_id,
                input_digest=input_digest, output_digest=output_digest)
        if str(validation).strip().upper() != "PASS":
            self._halt_with_receipt(
                target=target, reason=f"VALIDATION_FAILED_AT:{self._stage or 'START'}",
                actor_id=actor_id, input_digest=input_digest,
                output_digest=output_digest, validation=str(validation).strip().upper())
        if target == "ATTEST":
            producers = {self._actors[s] for s in ("PROPOSE", "EXECUTE")
                         if s in self._actors}
            if actor_id in producers:
                self._halt_with_receipt(
                    target=target, reason="SELF_ATTESTATION_BLOCKED",
                    actor_id=actor_id, input_digest=input_digest,
                    output_digest=output_digest)
        kept_approval = ""
        if target == "EXECUTE":
            if self._gate_preapproved:
                # verdict already obtained via ensure_approved() BEFORE
                # the EXECUTE handler ran — consume it, ask nobody again.
                self._gate_preapproved = False
                kept_approval = approval_ref
            else:
                if not str(approval_ref or "").strip():
                    self._halt_with_receipt(
                        target=target, reason="APPROVAL_REQUIRED",
                        actor_id=actor_id,
                        input_digest=input_digest,
                        output_digest=output_digest)
                verdict = "DENIED"
                if self._approval_gate is not None:
                    verdict = str(self._approval_gate({
                        "cycle_id": self._cycle_id, "stage": target,
                        "actor_id": actor_id, "approval_ref": approval_ref,
                    }))
                if verdict != "APPROVED":
                    self._halt_with_receipt(
                        target=target, reason="APPROVAL_DENIED",
                        actor_id=actor_id,
                        input_digest=input_digest,
                        output_digest=output_digest)
                kept_approval = approval_ref
        rec = TransitionReceipt(
            cycle_id=self._cycle_id, sequence=len(self._receipts) + 1,
            from_stage=self._stage or "START", to_stage=target,
            actor_id=actor_id, input_digest=input_digest,
            output_digest=output_digest, code_version=self._code_version,
            validation="PASS", approval_ref=kept_approval,
            requested_at=_now(),
            prev_transition_hash=self._receipts[-1].transition_hash
            if self._receipts else "",
        )
        alg, sig = self._signer.sign(rec.transition_hash)
        object.__setattr__(rec, "signature_alg", alg)
        object.__setattr__(rec, "signature", sig)
        self._receipts.append(rec)
        self._stage = target
        self._actors[target] = actor_id
        return rec

    def verify_chain(self, signer: ReceiptSigner | None = None) -> dict[str, Any]:
        s = signer if signer is not None else self._signer
        prev = ""
        for rec in self._receipts:
            if canonical_digest(_receipt_payload(rec)) != rec.transition_hash \
                    or rec.prev_transition_hash != prev:
                return {"chain_valid": False, "signatures_valid": False,
                        "transition_count": len(self._receipts)}
            if not s.verify(rec.transition_hash, rec.signature_alg, rec.signature):
                return {"chain_valid": True, "signatures_valid": False,
                        "transition_count": len(self._receipts)}
            prev = rec.transition_hash
        return {"chain_valid": True, "signatures_valid": True,
                "transition_count": len(self._receipts)}

    def snapshot(self) -> dict[str, Any]:
        """JSON-able, independently verifiable snapshot of the whole cycle."""
        return {
            "version": SELF_EVOLUTION_VERSION,
            "cycle_id": self._cycle_id,
            "code_version": self._code_version,
            "stage": self.current_stage,
            "halted": self._halted,
            "halt_reason": self._halt_reason,
            "receipts": [{
                "cycle_id": r.cycle_id, "sequence": r.sequence,
                "from_stage": r.from_stage, "to_stage": r.to_stage,
                "actor_id": r.actor_id, "input_digest": r.input_digest,
                "output_digest": r.output_digest,
                "code_version": r.code_version, "validation": r.validation,
                "approval_ref": r.approval_ref, "requested_at": r.requested_at,
                "prev_transition_hash": r.prev_transition_hash,
                "transition_hash": r.transition_hash,
                "signature_alg": r.signature_alg, "signature": r.signature,
            } for r in self._receipts],
        }


def verify_snapshot(snapshot: dict[str, Any],
                    signer: ReceiptSigner) -> dict[str, Any]:
    """Independently re-derive the whole receipt chain from a snapshot."""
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
                   if k not in ("transition_hash", "signature_alg", "signature")}
        recomputed = canonical_digest(payload)
        if recomputed != r.get("transition_hash") \
                or r.get("prev_transition_hash") != prev:
            return {"chain_valid": False, "signatures_valid": False,
                    "transition_count": len(receipts)}
        if not signer.verify(recomputed, r.get("signature_alg", ""),
                             r.get("signature", "")):
            return {"chain_valid": True, "signatures_valid": False,
                    "transition_count": len(receipts)}
        prev = recomputed
    return {"chain_valid": True, "signatures_valid": True,
            "transition_count": len(receipts)}
