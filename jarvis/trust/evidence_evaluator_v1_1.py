from __future__ import annotations

import hashlib
import json
import math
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
    include_superseded_as_weak: bool = False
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
    exclusion_reasons: tuple[tuple[str, str], ...]
    independent_supporting_groups: int
    independent_contradicting_groups: int
    verification_eligibility: str
    rationale: str
    evidence_order_digest: str


class RegistryEvidenceEvaluator:
    """
    Conservative Evidence Evaluator.
    Hash/entropy ordering is reproducibility metadata only.
    It does not establish truth, independence, or verification.
    """

    NON_VERIFIED_STATUSES = {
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
    def _timestamp(value: Optional[str]) -> datetime:
        if value is None:
            return datetime.now(timezone.utc)
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except (TypeError, ValueError) as exc:
            raise ValueError("timestamp must be ISO-8601") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("timestamp must include timezone")
        return parsed.astimezone(timezone.utc)

    @staticmethod
    def _metadata(raw: Optional[str]) -> dict[str, Any]:
        if not raw:
            return {}
        try:
            value = json.loads(raw)
        except (TypeError, ValueError):
            return {}
        return value if isinstance(value, dict) else {}

    @staticmethod
    def _quantum_inspired_order(ids: list[str]) -> tuple[list[str], str]:
        """
        Deterministic hash-based ordering inspired by entropy-based
        search heuristics. Not quantum computation and not a trust score.
        """
        ranked = sorted(
            ids,
            key=lambda item: hashlib.sha256(
                ("OMNIA-EVIDENCE-ORDER-v1:" + item).encode("utf-8")
            ).hexdigest(),
        )
        payload = "\n".join(ranked).encode("utf-8")
        digest = hashlib.sha256(payload).hexdigest()
        return ranked, digest

    @staticmethod
    def _entropy(group_ids: set[str]) -> float:
        if not group_ids:
            return 0.0
        counts: dict[str, int] = {}
        for group in group_ids:
            counts[group] = counts.get(group, 0) + 1
        total = sum(counts.values())
        probabilities = [count / total for count in counts.values()]
        return -sum(p * math.log2(p) for p in probabilities if p > 0)

    def evaluate_claim(
        self,
        claim_id: str,
        policy: Optional[EvaluationPolicy] = None,
    ) -> AssessmentDecision:
        if not isinstance(claim_id, str) or not claim_id.strip():
            raise ValueError("claim_id must not be empty")

        cfg = policy or EvaluationPolicy()
        ref_dt = self._timestamp(cfg.as_of)
        evaluated_at = ref_dt.isoformat()
        links = self.registry.get_links_for_claim(claim_id.strip())

        supporting: list[str] = []
        contradicting: list[str] = []
        contextual: list[str] = []
        excluded: list[str] = []
        exclusion_reasons: list[tuple[str, str]] = []
        support_groups: set[str] = set()
        contradict_groups: set[str] = set()
        expired_seen = False

        def exclude(evidence_id: str, reason: str) -> None:
            excluded.append(evidence_id)
            exclusion_reasons.append((evidence_id, reason))

        for link in links:
            evidence_id = str(link.get("evidence_id", ""))
            stance = str(link.get("stance", ""))
            record = self.registry.get_evidence(evidence_id)

            if record is None:
                exclude(evidence_id, "RECORD_NOT_FOUND")
                continue

            lifecycle = str(record.get("lifecycle_state", ""))

            if lifecycle == EvidenceLifecycleState.RETRACTED.value:
                if cfg.exclude_retracted:
                    exclude(evidence_id, "RETRACTED")
                    continue

            if lifecycle == EvidenceLifecycleState.SUPERSEDED.value:
                if not cfg.include_superseded_as_weak:
                    exclude(evidence_id, "SUPERSEDED")
                    continue

            valid_from = record.get("valid_from")
            valid_until = record.get("valid_until")

            try:
                if valid_from:
                    start = self._timestamp(str(valid_from))
                    if ref_dt < start:
                        exclude(evidence_id, "NOT_YET_VALID")
                        continue

                if valid_until:
                    end = self._timestamp(str(valid_until))
                    if ref_dt > end:
                        expired_seen = True
                        exclude(evidence_id, "EXPIRED")
                        continue
            except ValueError:
                exclude(evidence_id, "INVALID_VALIDITY_TIMESTAMP")
                continue

            metadata = self._metadata(record.get("metadata_json"))
            raw_group = metadata.get(cfg.independence_metadata_key)
            if isinstance(raw_group, str) and raw_group.strip():
                group = "GROUP:" + raw_group.strip()
            else:
                group = "UNGROUPED:" + evidence_id

            if lifecycle == EvidenceLifecycleState.SUPERSEDED.value:
                # Weak/superseded evidence is retained as context only.
                contextual.append(evidence_id)
                continue

            if stance == EvidenceLinkStance.SUPPORTS.value:
                supporting.append(evidence_id)
                support_groups.add(group)
            elif stance == EvidenceLinkStance.CONTRADICTS.value:
                contradicting.append(evidence_id)
                contradict_groups.add(group)
            elif stance in {
                EvidenceLinkStance.CONTEXTUALIZES.value,
                EvidenceLinkStance.VALIDATES_REF.value,
            }:
                contextual.append(evidence_id)
            else:
                exclude(evidence_id, "UNKNOWN_LINK_STANCE")

        has_support = bool(supporting)
        has_contradiction = bool(contradicting)

        if has_support and has_contradiction:
            status = EpistemicStatus.CONFLICTED
            rationale = "Active supporting and contradicting evidence coexist."
        elif has_support:
            status = EpistemicStatus.SUPPORTED
            rationale = "Active supporting evidence exists; VERIFIED is not inferred."
        elif has_contradiction:
            status = EpistemicStatus.CONTRADICTED
            rationale = "Active contradicting evidence exists."
        elif contextual:
            status = EpistemicStatus.OBSERVED
            rationale = "Only contextual or superseded evidence remains."
        elif expired_seen:
            status = EpistemicStatus.STALE
            rationale = "Evidence was excluded because its validity period expired."
        else:
            status = EpistemicStatus.UNKNOWN
            rationale = "No eligible directional evidence; UNKNOWN is preserved."

        all_ids = supporting + contradicting + contextual + excluded
        ordered_ids, order_digest = self._quantum_inspired_order(all_ids)

        rationale += (
            f" Hash-order digest={order_digest[:16]}; "
            "group counts are metadata-derived and do not prove independence."
        )

        return AssessmentDecision(
            claim_id=claim_id.strip(),
            evaluated_at=evaluated_at,
            recommended_status=status,
            supporting_evidence_ids=tuple(supporting),
            contradicting_evidence_ids=tuple(contradicting),
            contextual_evidence_ids=tuple(contextual),
            excluded_evidence_ids=tuple(excluded),
            exclusion_reasons=tuple(exclusion_reasons),
            independent_supporting_groups=len(support_groups),
            independent_contradicting_groups=len(contradict_groups),
            verification_eligibility="REQUIRES_INDEPENDENT_VALIDATION",
            rationale=rationale,
            evidence_order_digest=order_digest,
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
            raise EvidenceEvaluatorError("claim_engine is required")

        if decision.recommended_status not in self.NON_VERIFIED_STATUSES:
            raise UnsupportedAssessmentTransition(
                "Evaluator cannot automatically apply this status"
            )

        current = self.claim_engine.get_claim(decision.claim_id)
        if current is None:
            raise EvidenceEvaluatorError("claim not found")

        current_status = current.get("status")
        target_status = decision.recommended_status.value

        allowed = self.claim_engine.TRANSITIONS.get(current_status, set())
        if target_status not in allowed:
            raise UnsupportedAssessmentTransition(
                f"Transition {current_status} -> {target_status} is not allowed"
            )

        refs = evidence_refs if evidence_refs is not None else list(dict.fromkeys(
            decision.supporting_evidence_ids
            + decision.contradicting_evidence_ids
            + decision.contextual_evidence_ids
        ))

        self.claim_engine.transition(
            decision.claim_id,
            decision.recommended_status,
            actor_id=actor_id,
            reason=(reason or decision.rationale).strip(),
            evidence_refs=refs,
            occurred_at=occurred_at or decision.evaluated_at,
        )
