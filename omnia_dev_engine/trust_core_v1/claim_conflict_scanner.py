from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from omnia_dev_engine.trust_core_v1.governed_evidence_graph import (
    EvidenceNode,
    GovernedEvidenceGraph,
)

CONFLICT_NODE_KIND = "CONFLICT"


def normalize_claim_text(text: str) -> str:
    return " ".join(text.strip().lower().split())


def parse_key_value(text: str) -> tuple[str, str] | None:
    normalized = normalize_claim_text(text)
    if ":" not in normalized:
        return None
    key, _, value = normalized.partition(":")
    key = key.strip()
    value = value.strip()
    if not key or not value:
        return None
    return key, value


@dataclass(frozen=True)
class ClaimConflict:
    left_node_id: str
    right_node_id: str
    key: str
    left_value: str
    right_value: str
    summary: str


class ClaimConflictScanner:
    """Deterministic textual conflict detection over governed CLAIM nodes."""

    def __init__(self, graph: GovernedEvidenceGraph) -> None:
        self._graph = graph

    def existing_claims(self) -> list[dict[str, Any]]:
        return [entry["node"] for entry in self._graph.nodes("CLAIM")]

    def scan_against_existing(self, new_content: str, new_node_id: str) -> list[ClaimConflict]:
        parsed_new = parse_key_value(new_content)
        if parsed_new is None:
            return []
        new_key, new_value = parsed_new
        conflicts: list[ClaimConflict] = []
        for claim in self.existing_claims():
            if claim["node_id"] == new_node_id:
                continue
            parsed = parse_key_value(claim["content"])
            if parsed is None:
                continue
            key, value = parsed
            if key == new_key and value != new_value:
                conflicts.append(ClaimConflict(
                    left_node_id=new_node_id,
                    right_node_id=claim["node_id"],
                    key=key,
                    left_value=new_value,
                    right_value=value,
                    summary=f"Claims disagree on '{key}': '{new_value}' vs '{value}'",
                ))
        return conflicts

    def record_conflicts(
        self,
        *,
        execution_id: str,
        subject_id: str,
        conflicts: list[ClaimConflict],
        detected_at: str,
    ) -> dict[str, Any]:
        recorded: list[dict[str, Any]] = []
        for conflict in conflicts:
            conflict_id = f"conflict:{conflict.left_node_id}:{conflict.right_node_id}:{conflict.key}"
            if self._graph.has(conflict_id):
                continue
            node = EvidenceNode(
                node_id=conflict_id,
                kind=CONFLICT_NODE_KIND,
                content=conflict.summary,
                created_at=detected_at,
                refs=(conflict.left_node_id, conflict.right_node_id),
            )
            result = self._graph.record_node(
                execution_id=f"{execution_id}:{conflict_id}",
                subject_id=subject_id,
                node=node,
            )
            recorded.append({
                "conflict_id": conflict_id,
                "status": result["status"],
                "error_note": result["error_note"],
            })
        return {"recorded": recorded}
