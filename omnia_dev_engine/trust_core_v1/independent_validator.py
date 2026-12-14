from __future__ import annotations

from dataclasses import dataclass

from omnia_dev_engine.trust_core_v1.claim_engine import ClaimEngine
from omnia_dev_engine.trust_core_v1.dependency_graph import SourceDependencyGraph
from omnia_dev_engine.trust_core_v1.evidence_registry import EvidenceRegistry
from omnia_dev_engine.trust_core_v1.source_registry import SourceRegistry
from omnia_dev_engine.trust_core_v1.universal_data_model import Verification, _require_non_empty, _require_timestamp


@dataclass
class IndependentValidator:
    """Evaluates claims and evidence without builder self-verification or consensus shortcuts."""

    verifier_id: str
    claim_engine: ClaimEngine
    evidence_registry: EvidenceRegistry
    source_registry: SourceRegistry
    dependency_graph: SourceDependencyGraph

    def __post_init__(self) -> None:
        _require_non_empty(self.verifier_id, "verifier_id")
        if self.verifier_id.strip().upper().startswith(("BUILDER", "SELF", "NONE")):
            raise ValueError("IndependentValidator cannot use a builder or self verifier_id")

    def validate_claim(
        self,
        verification_id: str,
        claim_id: str,
        evaluated_at: str,
        requested_by: str,
        external_attestation_present: bool = False,
    ) -> Verification:
        _require_non_empty(verification_id, "verification_id")
        _require_timestamp(evaluated_at, "evaluated_at")
        _require_non_empty(requested_by, "requested_by")

        if requested_by.strip().upper().startswith("BUILDER"):
            return Verification(
                verification_id=verification_id,
                target_id=claim_id,
                verifier_id=self.verifier_id,
                evaluated_at=evaluated_at,
                status="REJECTED",
                verified=False,
                reasons=("SELF_VERIFICATION_REQUEST_REJECTED",),
            )

        claim = self.claim_engine.get_claim(claim_id)
        linked_evidence = self.evidence_registry.by_claim(claim_id)
        if not claim.source_ids or not linked_evidence:
            return Verification(
                verification_id=verification_id,
                target_id=claim_id,
                verifier_id=self.verifier_id,
                evaluated_at=evaluated_at,
                status="UNKNOWN",
                verified=False,
                reasons=("INSUFFICIENT_SOURCE_OR_EVIDENCE_PRESERVES_UNKNOWN",),
            )

        missing_sources: list[str] = []
        for sid in claim.source_ids:
            try:
                self.source_registry.get_source(sid)
            except KeyError:
                missing_sources.append(sid)

        if missing_sources:
            return Verification(
                verification_id=verification_id,
                target_id=claim_id,
                verifier_id=self.verifier_id,
                evaluated_at=evaluated_at,
                status="UNKNOWN",
                verified=False,
                reasons=("MISSING_REGISTERED_SOURCE",),
                metadata={"missing_sources": missing_sources},
            )

        dep_assessment = self.dependency_graph.assess_source_set_independence(claim.source_ids, evaluated_at)
        reasons: list[str] = [
            f"SOURCES_PRESENT:{len(claim.source_ids)}",
            f"EVIDENCE_COUNT:{len(linked_evidence)}",
            f"SOURCE_INDEPENDENCE:{dep_assessment['independence_state']}",
        ]

        # Even with external attestation, preserve verified=False until full external review protocol completes.
        if not external_attestation_present:
            reasons.append("AWAITING_EXTERNAL_ATTESTATION")

        return Verification(
            verification_id=verification_id,
            target_id=claim_id,
            verifier_id=self.verifier_id,
            evaluated_at=evaluated_at,
            status="PENDING_INDEPENDENT_REVIEW",
            verified=False,
            reasons=tuple(reasons),
            metadata={"dependency_assessment": dep_assessment},
        )
