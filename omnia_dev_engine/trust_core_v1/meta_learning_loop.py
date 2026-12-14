from __future__ import annotations

from dataclasses import dataclass, field

from omnia_dev_engine.trust_core_v1.knowledge_graph import EvaluationFeedbackRecord
from omnia_dev_engine.trust_core_v1.universal_data_model import _require_non_empty, _require_timestamp

VALID_META_SOURCES: tuple[str, ...] = (
    "INDEPENDENT_EVALUATOR",
    "REFERENCE_AUDIT",
    "EXTERNAL_ATTESTATION",
)

BLOCKED_META_SOURCES: tuple[str, ...] = (
    "MODEL_CONSENSUS",
    "MODEL_AGREEMENT",
    "SELF_RATING",
    "SELF_EVALUATION",
)


@dataclass(frozen=True)
class ModelPerformanceEntry:
    entry_id: str
    model_or_agent_id: str
    task_domain: str
    recorded_at: str
    feedback_source: str
    outcome_state: str
    score_weight: float
    feedback_id: str
    notes: str = ""

    def __post_init__(self) -> None:
        _require_non_empty(self.entry_id, "entry_id")
        _require_non_empty(self.model_or_agent_id, "model_or_agent_id")
        _require_non_empty(self.task_domain, "task_domain")
        _require_timestamp(self.recorded_at, "recorded_at")
        src = self.feedback_source.strip().upper()
        if src in BLOCKED_META_SOURCES or src not in VALID_META_SOURCES:
            raise ValueError(f"Blocked or unapproved meta-learning feedback source: {self.feedback_source}")
        _require_non_empty(self.outcome_state, "outcome_state")
        _require_non_empty(self.feedback_id, "feedback_id")


@dataclass
class MetaLearningLoop:
    """Tracks model/agent history strictly from verified/reference evaluation feedback."""

    _entries: dict[str, list[ModelPerformanceEntry]] = field(default_factory=dict)

    def ingest_feedback(
        self,
        entry_id: str,
        feedback: EvaluationFeedbackRecord,
        task_domain: str = "GENERAL",
        score_weight: float = 1.0,
    ) -> ModelPerformanceEntry:
        src = feedback.source_kind.strip().upper()
        if src in BLOCKED_META_SOURCES or src not in VALID_META_SOURCES:
            raise ValueError(f"Cannot learn from feedback source: {feedback.source_kind}")

        entry = ModelPerformanceEntry(
            entry_id=entry_id,
            model_or_agent_id=feedback.model_or_agent_id,
            task_domain=task_domain,
            recorded_at=feedback.recorded_at,
            feedback_source=src,
            outcome_state=feedback.outcome_state,
            score_weight=score_weight,
            feedback_id=feedback.feedback_id,
            notes=feedback.notes,
        )
        self._entries.setdefault(entry.model_or_agent_id, []).append(entry)
        return entry

    def history_for(self, model_or_agent_id: str) -> tuple[ModelPerformanceEntry, ...]:
        return tuple(self._entries.get(model_or_agent_id.strip(), ()))

    def rank_models_by_evaluated_support(self, task_domain: str | None = None) -> list[dict[str, object]]:
        """Ranks candidates strictly by evaluated SUPPORTED vs CONTRADICTED/CONFLICTED/REVOKED feedback."""
        rankings: list[dict[str, object]] = []
        for actor_id, records in sorted(self._entries.items()):
            filtered = [r for r in records if task_domain is None or r.task_domain == task_domain.strip()]
            supported_score = sum(r.score_weight for r in filtered if r.outcome_state == "SUPPORTED")
            penalty_score = sum(
                r.score_weight
                for r in filtered
                if r.outcome_state in {"CONTRADICTED", "CONFLICTED", "REVOKED", "STALE"}
            )
            net_score = round(supported_score - penalty_score, 4)
            rankings.append(
                {
                    "model_or_agent_id": actor_id,
                    "evaluated_records": len(filtered),
                    "supported_weight": supported_score,
                    "penalty_weight": penalty_score,
                    "net_evaluated_score": net_score,
                    "verified_claim": False,
                }
            )
        rankings.sort(key=lambda item: float(item["net_evaluated_score"]), reverse=True)
        return rankings
