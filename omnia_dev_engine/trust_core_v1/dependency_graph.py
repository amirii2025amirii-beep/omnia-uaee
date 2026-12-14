from __future__ import annotations

from dataclasses import dataclass, field

from omnia_dev_engine.trust_core_v1.universal_data_model import Dependency, _require_non_empty, _require_timestamp

ALLOWED_INDEPENDENCE_STATES: tuple[str, ...] = (
    "UNKNOWN",
    "SHARED_ORIGIN_DEPENDENT",
    "DIRECT_DEPENDENT",
    "INDIRECT_DEPENDENT",
    "EVIDENCED_INDEPENDENT",
)


@dataclass
class SourceDependencyGraph:
    """Tracks direct, indirect, and shared-origin dependencies without assuming independence."""

    _edges: dict[str, Dependency] = field(default_factory=dict)
    _source_origins: dict[str, set[str]] = field(default_factory=dict)

    def link_origin(self, source_id: str, origin_id: str) -> None:
        _require_non_empty(source_id, "source_id")
        _require_non_empty(origin_id, "origin_id")
        self._source_origins.setdefault(source_id.strip(), set()).add(origin_id.strip())

    def add_dependency(self, dep: Dependency) -> Dependency:
        if dep.dependency_id in self._edges:
            raise ValueError(f"Duplicate dependency_id: {dep.dependency_id}")
        if dep.independence_state not in ALLOWED_INDEPENDENCE_STATES:
            raise ValueError(f"Invalid independence_state: {dep.independence_state}")
        # Never allow EVIIDENCED_INDEPENDENT without explicit supporting evidence_refs.
        if dep.independence_state == "EVIDENCED_INDEPENDENT" and not dep.evidence_refs:
            raise ValueError("EVIDENCED_INDEPENDENT requires explicit evidence_refs")
        self._edges[dep.dependency_id] = dep
        return dep

    def find_shared_origins(self, source_ids: tuple[str, ...]) -> dict[str, list[str]]:
        origin_to_sources: dict[str, list[str]] = {}
        for sid in dict.fromkeys(s.strip() for s in source_ids if s.strip()):
            for orig in sorted(self._source_origins.get(sid, ())):
                origin_to_sources.setdefault(orig, []).append(sid)
        return {orig: srcs for orig, srcs in origin_to_sources.items() if len(srcs) > 1}

    def assess_source_set_independence(self, source_ids: tuple[str, ...], recorded_at: str) -> dict[str, object]:
        _require_timestamp(recorded_at, "recorded_at")
        unique_sources = tuple(dict.fromkeys(s.strip() for s in source_ids if s.strip()))
        shared = self.find_shared_origins(unique_sources)

        direct_or_indirect_links = [
            d
            for d in self._edges.values()
            if d.source_entity_id in unique_sources and d.target_entity_id in unique_sources
        ]

        if len(unique_sources) < 2:
            state = "UNKNOWN"
            reason = "INSUFFICIENT_DISTINCT_SOURCES"
        elif shared:
            state = "SHARED_ORIGIN_DEPENDENT"
            reason = "SHARED_UPSTREAM_ORIGIN_DETECTED"
        elif direct_or_indirect_links:
            state = "DIRECT_DEPENDENT"
            reason = "EXPLICIT_DEPENDENCY_EDGE_BETWEEN_SOURCES"
        else:
            # Absence of observed edges alone does not prove independence without evidence.
            evidenced = [d for d in direct_or_indirect_links if d.independence_state == "EVIDENCED_INDEPENDENT" and d.evidence_refs]
            if evidenced:
                state = "EVIDENCED_INDEPENDENT"
                reason = "EVIDENCE_SUPPORTED_INDEPENDENCE"
            else:
                state = "UNKNOWN"
                reason = "UNPROVEN_INDEPENDENCE_ASSUMPTION_BLOCKED"

        return {
            "assessed_at": recorded_at,
            "sources": list(unique_sources),
            "independence_state": state,
            "shared_origins": shared,
            "reason": reason,
        }
