from __future__ import annotations

from dataclasses import dataclass, field
import json
from typing import Any

from omnia_dev_engine.trust_core_v1.universal_data_model import (
    EvidenceReceipt,
    _require_non_empty,
    _require_timestamp,
    canonical_digest,
)

# Phase 101 - Proof-Carrying Receipts (design:
# docs/OMNIA_PROOF_CARRYING_RECEIPTS_DESIGN_20261228.md). Per-claim
# epistemic status, fail-closed. The receipt digest already covers the
# claims list, so the field is protected by the existing content_hash.
EPISTEMIC_STATUSES = ("OBSERVED", "INFERRED", "UNKNOWN")


class ProofCarryingReceiptError(ValueError):
    """Fail-closed per-claim epistemic-status violation (reason in args[0])."""


def _validate_claim_epistemics(
    claim_list: list[dict[str, Any]],
    evidence_list: list[dict[str, Any]],
) -> None:
    """Fail-closed rules v1 (design section 3).

    - only the three literals are accepted (case-sensitive);
    - OBSERVED needs at least one evidence_id linked in THIS receipt;
    - INFERRED needs a non-empty derivation note;
    - a missing epistemic_status means UNKNOWN (backward compatible).
    """
    evidence_ids = {
        str(e.get("evidence_id", ""))
        for e in evidence_list
        if e.get("evidence_id")
    }
    for claim in claim_list:
        status = claim.get("epistemic_status", "UNKNOWN")
        if status not in EPISTEMIC_STATUSES:
            raise ProofCarryingReceiptError(
                "PROOF_CARRYING_BAD_STATUS:%s" % (status,))
        if status == "UNKNOWN":
            continue
        linked = {str(eid) for eid in (claim.get("evidence_ids") or ())}
        if claim.get("evidence_id"):
            linked.add(str(claim["evidence_id"]))
        if status == "OBSERVED":
            if not linked or not (linked & evidence_ids):
                raise ProofCarryingReceiptError(
                    "PROOF_CARRYING_OBSERVED_NEEDS_EVIDENCE:%s"
                    % str(claim.get("claim_id", "")))
        elif status == "INFERRED":
            derivation = claim.get("derivation")
            if not isinstance(derivation, str) or not derivation.strip():
                raise ProofCarryingReceiptError(
                    "PROOF_CARRYING_INFERRED_NEEDS_DERIVATION:%s"
                    % str(claim.get("claim_id", "")))


@dataclass
class EvidenceReceiptGenerator:
    """Builds reproducible structured audit receipts from recorded Trust Core artifacts."""

    _receipts: dict[str, dict[str, Any]] = field(default_factory=dict)

    def build_receipt(
        self,
        receipt_id: str,
        task_id: str,
        agent: dict[str, Any],
        created_at: str,
        claims: list[dict[str, Any]] | None = None,
        sources: list[dict[str, Any]] | None = None,
        evidence: list[dict[str, Any]] | None = None,
        source_dependencies: list[dict[str, Any]] | None = None,
        actions: list[dict[str, Any]] | None = None,
        validation_status: str = "UNKNOWN",
        independently_verified: bool = False,
        authorization_status: str = "NOT_AUTHORIZED",
        execution_status: str = "NOT_EXECUTED",
        final_state: str = "UNKNOWN",
    ) -> dict[str, Any]:
        _require_non_empty(receipt_id, "receipt_id")
        _require_non_empty(task_id, "task_id")
        _require_timestamp(created_at, "created_at")
        if not isinstance(agent, dict) or not agent.get("agent_id"):
            raise ValueError("agent dict with non-empty agent_id is required")

        # Enforce structural invariant: independently_verified can never be True without external attestation.
        effective_verified = False
        if independently_verified and validation_status != "VERIFIED":
            raise ValueError("independently_verified=True requires validation_status='VERIFIED'")

        claim_list = list(claims or [])
        source_list = list(sources or [])
        evidence_list = list(evidence or [])
        dep_list = list(source_dependencies or [])
        action_list = list(actions or [])

        # Phase 101: per-claim epistemic validation, fail-closed.
        _validate_claim_epistemics(claim_list, evidence_list)

        model_receipt = EvidenceReceipt(
            receipt_id=receipt_id.strip(),
            task_id=task_id.strip(),
            agent_id=str(agent["agent_id"]).strip(),
            created_at=created_at,
            claim_ids=tuple(str(c.get("claim_id", "")) for c in claim_list if c.get("claim_id")),
            source_ids=tuple(str(s.get("source_id", "")) for s in source_list if s.get("source_id")),
            evidence_ids=tuple(str(e.get("evidence_id", "")) for e in evidence_list if e.get("evidence_id")),
            dependency_ids=tuple(str(d.get("dependency_id", "")) for d in dep_list if d.get("dependency_id")),
            action_ids=tuple(str(a.get("action_id", "")) for a in action_list if a.get("action_id")),
            authorization_status=authorization_status,
            execution_status=execution_status,
            validation_status=validation_status,
            independently_verified=effective_verified,
            final_state=final_state,
        )

        body: dict[str, Any] = {
            "receipt_id": model_receipt.receipt_id,
            "task_id": model_receipt.task_id,
            "created_at": model_receipt.created_at,
            "agent": {
                "agent_id": str(agent.get("agent_id", "")),
                "provider": str(agent.get("provider", "UNKNOWN")),
                "model": str(agent.get("model", "UNKNOWN")),
            },
            "claims": claim_list,
            "sources": source_list,
            "evidence": evidence_list,
            "source_dependencies": dep_list,
            "validation": {
                "status": validation_status,
                "independently_verified": effective_verified,
            },
            "authorization": {
                "status": authorization_status,
            },
            "actions": action_list,
            "execution": {
                "status": execution_status,
            },
            "final_state": final_state,
        }
        receipt_digest = canonical_digest(body)
        full_receipt = {
            **body,
            "audit": {
                "timestamp": created_at,
                "content_hash": receipt_digest,
                "model_receipt_hash": model_receipt.content_hash,
            },
        }
        self._receipts[model_receipt.receipt_id] = full_receipt
        return full_receipt

    def get_receipt(self, receipt_id: str) -> dict[str, Any]:
        if receipt_id not in self._receipts:
            raise KeyError(f"Unknown receipt_id: {receipt_id}")
        return json.loads(json.dumps(self._receipts[receipt_id], ensure_ascii=False))

    def verify_reproducibility(self, receipt_id: str) -> bool:
        rec = self.get_receipt(receipt_id)
        audit_block = dict(rec.get("audit", {}))
        recorded_hash = audit_block.get("content_hash")
        body_only = {k: v for k, v in rec.items() if k != "audit"}
        return canonical_digest(body_only) == recorded_hash
