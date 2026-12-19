from __future__ import annotations

from typing import Any

from omnia_dev_engine.trust_core_v1.collective_memory import (
    GovernedCollectiveMemory,
    MemoryEntry,
)
from omnia_dev_engine.trust_core_v1.governed_evidence_graph import (
    GovernedEvidenceGraph,
)

MEM_REF_PREFIX = "mem:"
NODE_REF_PREFIX = "node:"


class CrossLinkVerifier:
    """Validates cross-store references between collective memory and the evidence graph."""

    def __init__(self, memory: GovernedCollectiveMemory, graph: GovernedEvidenceGraph) -> None:
        self._memory = memory
        self._graph = graph

    def _dangling(self, ref: str) -> bool:
        if ref.startswith(MEM_REF_PREFIX):
            return not self._memory.has(ref[len(MEM_REF_PREFIX):])
        if ref.startswith(NODE_REF_PREFIX):
            return not self._graph.has(ref[len(NODE_REF_PREFIX):])
        return True

    def dangling_refs(self, refs: tuple[str, ...]) -> list[str]:
        return [ref for ref in refs if self._dangling(ref)]

    def full_report(self) -> dict[str, Any]:
        dangling = []
        for stored in self._memory.all_entries():
            for ref in stored["entry"]["refs"]:
                if self._dangling(ref):
                    dangling.append({"entry_id": stored["entry"]["entry_id"], "ref": ref})
        return {
            "memory_entries": self._memory.count(),
            "graph_nodes": self._graph.count(),
            "memory_chain_valid": self._memory.verify_chain(),
            "graph_chain_valid": self._graph.verify_chain(),
            "dangling_refs": dangling,
        }


class GovernedLinkedMemory:
    """Memory writes whose refs may point at memory entries or evidence-graph nodes."""

    def __init__(
        self,
        memory: GovernedCollectiveMemory,
        graph: GovernedEvidenceGraph,
        verifier: CrossLinkVerifier | None = None,
    ) -> None:
        self._memory = memory
        self._graph = graph
        self._verifier = verifier or CrossLinkVerifier(memory, graph)

    def write_linked(self, *, execution_id: str, entry: MemoryEntry) -> dict[str, Any]:
        dangling = self._verifier.dangling_refs(entry.refs)
        if dangling:
            raise ValueError(f"DANGLING_CROSS_REF:{','.join(dangling)}")
        return self._memory.write(execution_id=execution_id, entry=entry)

    def report(self) -> dict[str, Any]:
        return self._verifier.full_report()
