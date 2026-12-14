from __future__ import annotations

from dataclasses import dataclass

from omnia_dev_engine.trust_core_v1.evidence_registry import EvidenceRegistry
from omnia_dev_engine.trust_core_v1.universal_data_model import _require_non_empty, _require_timestamp


@dataclass(frozen=True)
class TemporalAssessment:
    evidence_id: str
    evaluated_at: str
    status: str
    is_valid: bool
    reasons: tuple[str, ...]


@dataclass
class TemporalValidator:
    """Checks evidence timestamps, validity intervals, expiration, and temporal consistency."""

    evidence_registry: EvidenceRegistry

    def evaluate_evidence(self, evidence_id: str, evaluated_at: str) -> TemporalAssessment:
        _require_non_empty(evidence_id, "evidence_id")
        _require_timestamp(evaluated_at, "evaluated_at")
        ev = self.evidence_registry.get_evidence(evidence_id)

        reasons: list[str] = []
        is_valid = True

        if ev.collected_at < ev.observed_at:
            is_valid = False
            reasons.append("COLLECTED_EARLIER_THAN_OBSERVED")

        if ev.valid_from is not None and ev.valid_until is not None and ev.valid_until < ev.valid_from:
            is_valid = False
            reasons.append("INVALID_VALIDITY_INTERVAL_ORDER")

        if ev.valid_from is not None and evaluated_at < ev.valid_from:
            is_valid = False
            reasons.append("NOT_YET_VALID")

        if ev.valid_until is not None and evaluated_at > ev.valid_until:
            is_valid = False
            reasons.append("EXPIRED_EVIDENCE")

        if not reasons:
            reasons.append("WITHIN_DECLARED_TEMPORAL_BOUNDS")

        status = "TEMPORALLY_VALID" if is_valid else "TEMPORALLY_INVALID_OR_STALE"
        return TemporalAssessment(
            evidence_id=ev.evidence_id,
            evaluated_at=evaluated_at,
            status=status,
            is_valid=is_valid,
            reasons=tuple(reasons),
        )
