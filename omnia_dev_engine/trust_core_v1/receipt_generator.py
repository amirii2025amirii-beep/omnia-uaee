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
