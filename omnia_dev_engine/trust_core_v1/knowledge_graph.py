from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from omnia_dev_engine.trust_core_v1.universal_data_model import (
    _require_non_empty,
    _require_timestamp,
    canonical_digest,
)

ALLOWED_KG_NODE_TYPES: tuple[str, ...] = (
    "CLAIM",
    "SOURCE",
    "ENTITY",
    "MODEL",
    "EVENT",
)

ALLOWED_KG_EDGE_TYPES: tuple[str, ...] = (
    "SUPPORTS",
    "CONTRADICTS",
    "DEPENDS_ON",
    "DERIVED_FROM",
)

ALLOWED_KG_STATES: tuple[str, ...] = (
    "UNKNOWN",
    "OBSERVED",
    "SUPPORTED",
    "CONTRADICTED",
    "CONFLICTED",
    "STALE",
    "REVOKED",
)


@dataclass(frozen=True)
class KnowledgeNode:
    node_id: str
    node_type: str
    title: str
    recorded_at: str
    scope: str = "GLOBAL"
    epistemic_state: str = "UNKNOWN"
    valid_from: str | None = None
    valid_until: str | None = None
    attributes: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _require_non_empty(self.node_id, "node_id")
        _require_non_empty(self.node_type, "node_type")
        if self.node_type not in ALLOWED_KG_NODE_TYPES:
            raise ValueError(f"Unsupported KG node_type: {self.node_type}")
        _require_non_empty(self.title, "title")
        _require_timestamp(self.recorded_at, "recorded_at")
        _require_non_empty(self.scope, "scope")
        if self.epistemic_state not in ALLOWED_KG_STATES:
            raise ValueError(f"Unsupported KG epistemic_state: {self.epistemic_state}")


@dataclass(frozen=True)
class KnowledgeEdge:
    edge_id: str
    src_id: str
    relation: str
    dst_id: str
    recorded_at: str
    confidence_note: str = "UNVERIFIED_RECORD"
    evidence_ids: tuple[str, ...] = ()
    edge_hash: str = field(init=False)

    def __post_init__(self) -> None:
        _require_non_empty(self.edge_id, "edge_id")
        _require_non_empty(self.src_id, "src_id")
        _require_non_empty(self.relation, "relation")
        if self.relation not in ALLOWED_KG_EDGE_TYPES:
            raise ValueError(f"Unsupported KG relation: {self.relation}")
        _require_non_empty(self.dst_id, "dst_id")
        _require_timestamp(self.recorded_at, "recorded_at")
        payload = {
            "edge_id": self.edge_id,
            "src_id": self.src_id,
            "relation": self.relation,
            "dst_id": self.dst_id,
            "recorded_at": self.recorded_at,
            "confidence_note": self.confidence_note,
            "evidence_ids": list(self.evidence_ids),
        }
        object.__setattr__(self, "edge_hash", canonical_digest(payload))


@dataclass(frozen=True)
class EvaluationFeedbackRecord:
    feedback_id: str
    model_or_agent_id: str
    target_claim_id: str
    recorded_at: str
    source_kind: str  # e.g. INDEPENDENT_EVALUATOR, REFERENCE_AUDIT (never MODEL_CONSENSUS alone)
    outcome_state: str
    notes: str = ""

    def __post_init__(self) -> None:
        _require_non_empty(self.feedback_id, "feedback_id")
        _require_non_empty(self.model_or_agent_id, "model_or_agent_id")
        _require_non_empty(self.target_claim_id, "target_claim_id")
        _require_timestamp(self.recorded_at, "recorded_at")
        _require_non_empty(self.source_kind, "source_kind")
        if self.source_kind.strip().upper() in {"MODEL_AGREEMENT", "MODEL_CONSENSUS", "SELF_RATING"}:
            raise ValueError("Feedback cannot rely on model consensus or self-rating alone")
        if self.outcome_state not in ALLOWED_KG_STATES:
            raise ValueError(f"Unsupported feedback outcome_state: {self.outcome_state}")


@dataclass
class KnowledgeGraphFoundation:
    """Additive knowledge graph and evidence-gated evaluation feedback log for OMNIA."""

    _nodes: dict[str, KnowledgeNode] = field(default_factory=dict)
    _edges: dict[str, KnowledgeEdge] = field(default_factory=dict)
    _feedback: list[EvaluationFeedbackRecord] = field(default_factory=list)

    def add_node(self, node: KnowledgeNode) -> KnowledgeNode:
        if node.node_id in self._nodes:
            raise ValueError(f"Duplicate KG node_id: {node.node_id}")
        self._nodes[node.node_id] = node
        return node

    def add_edge(self, edge: KnowledgeEdge) -> KnowledgeEdge:
        if edge.edge_id in self._edges:
            raise ValueError(f"Duplicate KG edge_id: {edge.edge_id}")
        if edge.src_id not in self._nodes:
            raise KeyError(f"Source node not in KG: {edge.src_id}")
        if edge.dst_id not in self._nodes:
            raise KeyError(f"Target node not in KG: {edge.dst_id}")
        self._edges[edge.edge_id] = edge
        return edge

    def record_evaluation_feedback(self, record: EvaluationFeedbackRecord) -> EvaluationFeedbackRecord:
        if record.target_claim_id not in self._nodes:
            raise KeyError(f"Target claim node not in KG: {record.target_claim_id}")
        self._feedback.append(record)
        current = self._nodes[record.target_claim_id]
        self._nodes[record.target_claim_id] = KnowledgeNode(
            node_id=current.node_id,
            node_type=current.node_type,
            title=current.title,
            recorded_at=current.recorded_at,
            scope=current.scope,
            epistemic_state=record.outcome_state,
            valid_from=current.valid_from,
            valid_until=current.valid_until,
            attributes={**current.attributes, "last_feedback_id": record.feedback_id, "last_feedback_at": record.recorded_at},
        )
        return record

    def neighbors(self, node_id: str, relation: str | None = None) -> tuple[KnowledgeEdge, ...]:
        if node_id not in self._nodes:
            raise KeyError(f"Unknown KG node_id: {node_id}")
        return tuple(
            e
            for e in self._edges.values()
            if (e.src_id == node_id or e.dst_id == node_id) and (relation is None or e.relation == relation)
        )

    def feedback_for_claim(self, claim_node_id: str) -> tuple[EvaluationFeedbackRecord, ...]:
        return tuple(f for f in self._feedback if f.target_claim_id == claim_node_id)
