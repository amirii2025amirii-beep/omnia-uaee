from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from jarvis.trust.evidence_evaluator_v1_1 import EvaluationPolicy, RegistryEvidenceEvaluator
from omnia_dev_engine.integration.uaee_evidence_ingest import ingest_uaee_evidence
from omnia_dev_engine.trust_core_v1.authorization_gate import AuthorizationGate
from omnia_dev_engine.trust_core_v1.claim_engine import ClaimEngine
from omnia_dev_engine.trust_core_v1.evidence_registry import EvidenceRegistry
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyEngine
from omnia_dev_engine.trust_core_v1.universal_data_model import Claim


@dataclass(frozen=True)
class ClaimEvaluationSnapshot:
    claim_id: str
    evidence_count: int
    unverified_count: int
    verified_count: int
    claim_status: str
    evaluator_decision: str
    gate_default_decision: str
    gate_can_execute: bool


class _TrustCoreRegistryLinkAdapter:
    """Bridges EvidenceRegistry.by_claim to RegistryEvidenceEvaluator's link lookup."""

    def __init__(self, registry: EvidenceRegistry) -> None:
        self._registry = registry

    def get_links_for_claim(self, claim_id: str) -> list[dict[str, object]]:
        return [
            {
                "claim_id": claim_id,
                "evidence_id": ev.evidence_id,
                "relation": "SUPPORTS",
                "verification_status": ev.verification_status,
                "retracted": False,
                "superseded_by": None,
                "recorded_at": (
                    getattr(ev, "recorded_at", None)
                    or getattr(ev, "created_at", None)
                    or getattr(ev, "ingested_at", None)
                    or getattr(ev, "timestamp", None)
                    or "1970-01-01T00:00:00Z"
                ),
                "metadata": {"provenance_id": ev.provenance_id},
            }
            for ev in self._registry.by_claim(claim_id)
        ]

    def get_evidence(self, evidence_id: str) -> dict[str, object] | None:
        ev = self._registry.get_evidence(evidence_id)
        if ev is None:
            return None
        meta = getattr(ev, "metadata", None) or {}
        status = getattr(ev, "verification_status", "UNVERIFIED")
        lifecycle_state = (
            meta.get("lifecycle_state")
            if isinstance(meta, dict) and meta.get("lifecycle_state")
            else ("ACTIVE" if status != "RETRACTED" else "RETRACTED")
        )
        return {
            "evidence_id": getattr(ev, "evidence_id", evidence_id),
            "verification_status": status,
            "lifecycle_state": lifecycle_state,
            "provenance_id": getattr(ev, "provenance_id", ""),
            "metadata": meta if isinstance(meta, dict) else {},
        }

    def __getattr__(self, name: str):
        return getattr(self._registry, name)


def evaluate_uaee_claim_readiness(
    repo_root: Path,
    claim_id: str = "UAEE-ABSORPTION",
    limit: int = 10,
) -> tuple[EvidenceRegistry, ClaimEngine, ClaimEvaluationSnapshot]:
    registry, _ = ingest_uaee_evidence(repo_root, limit=limit, claim_id=claim_id)
    evidences = registry.by_claim(claim_id)
    evidence_ids = tuple(e.evidence_id for e in evidences)
    provenance_id = "UAEE-FULL-ABSORPTION-BRIDGE"

    claim_engine = ClaimEngine()
    claim = Claim(
        claim_id=claim_id,
        claim_text=f"Ingested UAEE artifact batch ({len(evidence_ids)} evidence entries)",
        task_id="TASK-UAEE-ABSORPTION",
        agent_id="uaee_claim_eval",
        created_at="2026-12-29T00:00:00Z",
        claim_type="UAEE_EVIDENCE_BATCH",
        source_ids=(provenance_id,),
        evidence_ids=evidence_ids,
        status="UNKNOWN",
        metadata={
            "provenance_id": provenance_id,
            "uaee_evidence_status": "UNVERIFIED",
        },
    )
    claim_engine.register_claim(claim, reason="INGESTED_FROM_UAEE_MANIFEST")

    evaluator = RegistryEvidenceEvaluator(
        _TrustCoreRegistryLinkAdapter(registry),
        claim_engine,
    )
    policy = EvaluationPolicy(
        as_of="2026-12-29T02:00:00Z",
        allow_verified_recommendation=False,
    )
    assessment = evaluator.evaluate_claim(claim_id, policy)

    gate = AuthorizationGate(PolicyEngine())
    sample_subject = evidence_ids[0] if evidence_ids else f"CLAIM:{claim_id}"
    auth = gate.request_authorization(
        authorization_id="AUTH-CLAIM-CHECK-001",
        action_id="ACT-CLAIM-EVAL-001",
        subject_id=sample_subject,
        action_type="EVALUATE_CLAIM",
        scope="uaee_claim_eval",
        risk_level="HIGH",
        requested_at="2026-12-29T02:00:00Z",
    )

    unverified = sum(1 for e in evidences if e.verification_status != "VERIFIED")
    verified = sum(1 for e in evidences if e.verification_status == "VERIFIED")
    current_claim = claim_engine.get_claim(claim_id)

    decision_val = (
        assessment.get("decision")
        if isinstance(assessment, dict)
        else getattr(assessment, "recommended_status", getattr(assessment, "decision", "UNKNOWN"))
    )

    snap = ClaimEvaluationSnapshot(
        claim_id=claim_id,
        evidence_count=len(evidences),
        unverified_count=unverified,
        verified_count=verified,
        claim_status=current_claim.status,
        evaluator_decision=str(decision_val),
        gate_default_decision=auth.decision,
        gate_can_execute=gate.can_execute("AUTH-CLAIM-CHECK-001"),
    )
    return registry, claim_engine, snap
