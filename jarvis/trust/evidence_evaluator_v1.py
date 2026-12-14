from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

from jarvis.trust.claim_engine_v1 import ClaimEngine, EpistemicStatus
from jarvis.trust.evidence_registry_v1 import (
    EvidenceLifecycleState,
    EvidenceLinkStance,
    EvidenceRegistry,
)


class EvidenceEvaluatorError(Exception):
    pass


class UnsupportedAssessmentTransition(EvidenceEvaluatorError):
    pass


@dataclass(frozen=True)
class EvaluationPolicy:
    as_of: Optional[str] = None
    exclude_retracted: bool = True
    include_superseded_as_weak: bool = True
    independence_metadata_key: str = "independence_group"
    allow_verified_recommendation: bool = False


@dataclass(frozen=True)
class AssessmentDecision:
    claim_id: str
    evaluated_at: str
    recommended_status: EpistemicStatus
    supporting_evidence_ids: tuple[str, ...]
    contradicting_evidence_ids: tuple[str, ...]
    contextual_evidence_ids: tuple[str, ...]
    excluded_evidence_ids: tuple[str, ...]
    independent_supporting_groups: int
    independent_contradicting_groups: int
    verification_eligibility: str
    rationale: str


class RegistryEvidenceEvaluator:
    """Read-only evidence evaluator over EvidenceRegistry with explicit ClaimEngine bridge."""

    NON_CONSENSUS_RECOMMENDED_STATUSES: set[EpistemicStatus] = {
        EpistemicStatus.UNKNOWN,
        EpistemicStatus.OBSERVED,
        EpistemicStatus.SUPPORTED,
        EpistemicStatus.CONTRADICTED,
        EpistemicStatus.CONFLICTED,
        EpistemicStatus.STALE,
    }

    def __init__(
        self,
        registry: EvidenceRegistry,
        claim_engine: Optional[ClaimEngine] = None,
    ) -> None:
        self.registry = registry
        self.claim_engine = claim_engine

    @staticmethod
    def _parse_tz_timestamp(value: Optional[str]) -> datetime:
        if value is None:
            return datetime.now(timezone.utc)
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except (TypeError, ValueError) as exc:
            raise ValueError("timestamp must be ISO-8601") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("timestamp must include a timezone")
        return parsed.astimezone(timezone.utc)

    @staticmethod
    def _parse_metadata(metadata_json: Optional[str]) -> dict[str, Any]:
        if not metadata_json:
            return {}
        try:
            data = json.loads(metadata_json)
            return data if isinstance(data, dict) else {}
        except (TypeError, ValueError):
            return {}

    def _is_expired(self, record: dict[str, Any], ref_dt: datetime) -> bool:
        valid_until = record.get("valid_until")
        if not valid_until:
            return False
        until_dt = self._parse_tz_timestamp(str(valid_until))
        return ref_dt > until_dt

    def _independence_group(
        self,
        record: dict[str, Any],
        metadata: dict[str, Any],
        key: str,
    ) -> str:
        raw_group = metadata.get(key)
        if isinstance(raw_group, str) and raw_group.strip():
            return f"group:{raw_group.strip()}"
        evidence_id = str(record.get("evidence_id", ""))
        return f"ungrouped:{evidence_id}"

    def evaluate_claim(
        self,
        claim_id: str,
        policy: Optional[EvaluationPolicy] = None,
    ) -> AssessmentDecision:
        if not claim_id or not claim_id.strip():
            raise ValueError("claim_id must not be empty")

        cfg = policy or EvaluationPolicy()
        ref_dt = self._parse_tz_timestamp(cfg.as_of)
        evaluated_at = ref_dt.isoformat()

        links = self.registry.get_links_for_claim(claim_id.strip())
        if not links:
            return AssessmentDecision(
                claim_id=claim_id.strip(),
                evaluated_at=evaluated_at,
                recommended_status=EpistemicStatus.UNKNOWN,
                supporting_evidence_ids=(),
                contradicting_evidence_ids=(),
                contextual_evidence_ids=(),
                excluded_evidence_ids=(),
                independent_supporting_groups=0,
                independent_contradicting_groups=0,
                verification_eligibility="REQUIRES_INDEPENDENT_VALIDATION_REF",
                rationale="No linked evidence found; retaining UNKNOWN.",
            )

        supporting_ids: list[str] = []
        contradicting_ids: list[str] = []
        contextual_ids: list[str] = []
        excluded_ids: list[str] = []
        expired_seen = False

        support_groups: set[str] = set()
        contradict_groups: set[str] = set()

        for link in links:
            ev_id = str(link["evidence_id"])
            stance = str(link["stance"])
            record = self.registry.get_evidence(ev_id)
            if record is None:
                excluded_ids.append(ev_id)
                continue

            lifecycle = str(record.get("lifecycle_state", ""))
            if cfg.exclude_retracted and lifecycle == EvidenceLifecycleState.RETRACTED.value:
                excluded_ids.append(ev_id)
                continue

            if self._is_expired(record, ref_dt):
                expired_seen = True
                excluded_ids.append(ev_id)
                continue

            meta = self._parse_metadata(record.get("metadata_json"))
            group_key = self._independence_group(record, meta, cfg.independence_metadata_key)

            if stance == EvidenceLinkStance.SUPPORTS.value:
                supporting_ids.append(ev_id)
                support_groups.add(group_key)
            elif stance == EvidenceLinkStance.CONTRADICTS.value:
                contradicting_ids.append(ev_id)
                contradict_groups.add(group_key)
            elif stance in {
                EvidenceLinkStance.CONTEXTUALIZES.value,
                EvidenceLinkStance.VALIDATES_REF.value,
            }:
                contextual_ids.append(ev_id)

        has_sup = len(supporting_ids) > 0
        has_con = len(contradicting_ids) > 0
        has_ctx = len(contextual_ids) > 0

        if has_sup and has_con:
            status = EpistemicStatus.CONFLICTED
            rationale = (
                f"Conflicting active evidence: {len(supporting_ids)} supporting "
                f"({len(support_groups)} groups) vs {len(contradicting_ids)} contradicting "
                f"({len(contradict_groups)} groups)."
            )
        elif has_sup:
            status = EpistemicStatus.SUPPORTED
            rationale = (
                f"Supported by {len(supporting_ids)} active evidence record(s) across "
                f"{len(support_groups)} independence group(s); no VERIFIED claim."
            )
        elif has_con:
            status = EpistemicStatus.CONTRADICTED
            rationale = (
                f"Contradicted by {len(contradicting_ids)} active evidence record(s) across "
                f"{len(contradict_groups)} independence group(s)."
            )
        elif has_ctx:
            status = EpistemicStatus.OBSERVED
            rationale = (
                f"Observed via {len(contextual_ids)} contextual/reference link(s) "
                f"without directional support or contradiction."
            )
        elif expired_seen:
            status = EpistemicStatus.STALE
            rationale = f"Linked evidence expired relative to as_of={evaluated_at}."
        else:
            status = EpistemicStatus.UNKNOWN
            rationale = "No active valid evidence remained after filtering; retaining UNKNOWN."

        return AssessmentDecision(
            claim_id=claim_id.strip(),
            evaluated_at=evaluated_at,
            recommended_status=status,
            supporting_evidence_ids=tuple(supporting_ids),
            contradicting_evidence_ids=tuple(contradicting_ids),
            contextual_evidence_ids=tuple(contextual_ids),
            excluded_evidence_ids=tuple(excluded_ids),
            independent_supporting_groups=len(support_groups),
            independent_contradicting_groups=len(contradict_groups),
            verification_eligibility="REQUIRES_INDEPENDENT_VALIDATION_REF",
            rationale=rationale,
        )

    def apply_assessment(
        self,
        decision: AssessmentDecision,
        *,
        actor_id: str,
        reason: Optional[str] = None,
        evidence_refs: Optional[list[str]] = None,
        occurred_at: Optional[str] = None,
    ) -> None:
        if self.claim_engine is None:
            raise EvidenceEvaluatorError("claim_engine is required to apply assessment")
        if decision.recommended_status not in self.NON_CONSENSUS_RECOMMENDED_STATUSES:
            raise UnsupportedAssessmentTransition(
                f"cannot auto-apply status {decision.recommended_status.value} from evidence assessment"
            )

        refs = (
            list(evidence_refs)
            if evidence_refs is not None
            else list(
                dict.fromkeys(
                    [
                        *decision.supporting_evidence_ids,
                        *decision.contradicting_evidence_ids,
                        *decision.contextual_evidence_ids,
                    ]
                )
            )
        )
        final_reason = (reason or decision.rationale).strip()
        self.claim_engine.transition(
            decision.claim_id,
            decision.recommended_status,
            actor_id=actor_id,
            reason=final_reason,
            evidence_refs=refs,
            occurred_at=occurred_at,
        )
