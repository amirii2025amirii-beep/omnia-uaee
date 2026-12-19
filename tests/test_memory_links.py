import tempfile
import unittest
from pathlib import Path

from omnia_dev_engine.trust_core_v1.collective_memory import (
    CollectiveMemoryStore,
    GovernedCollectiveMemory,
    MemoryEntry,
)
from omnia_dev_engine.trust_core_v1.governed_evidence_graph import (
    EvidenceGraphStore,
    EvidenceNode,
    GovernedEvidenceGraph,
)
from omnia_dev_engine.trust_core_v1.memory_links import (
    CrossLinkVerifier,
    GovernedLinkedMemory,
)
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY = b"memory-links-test-key-000000000000000"[:32]
FIXED_TS = "2026-01-01T00:00:00+00:00"


def memory_entry(entry_id: str, content: str = "c", refs: tuple[str, ...] = ()) -> MemoryEntry:
    return MemoryEntry(entry_id=entry_id, agent_id="agent-1", key="fact",
                       content=content, created_at=FIXED_TS, refs=refs)


class TestLinks(unittest.TestCase):
    def _setup(self, d: str):
        rt = GovernedRuntime(signing_key=KEY)
        memory = GovernedCollectiveMemory(rt, CollectiveMemoryStore(Path(d) / "memory.jsonl"))
        memory.allow_writing()
        graph = GovernedEvidenceGraph(rt, EvidenceGraphStore(Path(d) / "graph.jsonl"))
        graph.allow_recording()
        graph.record_node(execution_id="g-1", subject_id="agent-1",
                          node=EvidenceNode(node_id="clm-1", kind="CLAIM",
                                            content="capital: paris", created_at=FIXED_TS))
        linked = GovernedLinkedMemory(memory, graph)
        return rt, memory, graph, linked

    def test_dangling_refs_detection(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, memory, graph, linked = self._setup(d)
            memory.write(execution_id="m-1", entry=memory_entry("e-1"))
            verifier = CrossLinkVerifier(memory, graph)
            self.assertEqual(verifier.dangling_refs(("mem:e-1", "node:clm-1")), [])
            self.assertEqual(verifier.dangling_refs(("mem:ghost",)), ["mem:ghost"])
            self.assertEqual(verifier.dangling_refs(("node:ghost",)), ["node:ghost"])
            self.assertEqual(verifier.dangling_refs(("bare-ref",)), ["bare-ref"])
            rt.close()

    def test_write_linked_with_valid_node_ref(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, memory, graph, linked = self._setup(d)
            result = linked.write_linked(
                execution_id="m-2",
                entry=memory_entry("e-1", "observed claim", refs=("node:clm-1",)),
            )
            self.assertEqual(result["status"], "EXECUTED")
            self.assertTrue(memory.verify_chain())
            self.assertTrue(graph.verify_chain())
            rt.close()

    def test_write_linked_rejects_missing_node_ref(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, memory, graph, linked = self._setup(d)
            with self.assertRaises(ValueError) as ctx:
                linked.write_linked(
                    execution_id="m-3",
                    entry=memory_entry("e-1", refs=("node:ghost",)),
                )
            self.assertIn("DANGLING_CROSS_REF:node:ghost", str(ctx.exception))
            self.assertEqual(memory.count(), 0)
            rt.close()

    def test_write_linked_rejects_unprefixed_ref(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, memory, graph, linked = self._setup(d)
            with self.assertRaises(ValueError) as ctx:
                linked.write_linked(execution_id="m-4", entry=memory_entry("e-1", refs=("e-0",)))
            self.assertIn("DANGLING_CROSS_REF:e-0", str(ctx.exception))
            rt.close()

    def test_report_green_state(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, memory, graph, linked = self._setup(d)
            memory.write(execution_id="m-5", entry=memory_entry("e-1", refs=("node:clm-1",)))
            report = linked.report()
            self.assertEqual(report["memory_entries"], 1)
            self.assertEqual(report["graph_nodes"], 1)
            self.assertTrue(report["memory_chain_valid"])
            self.assertTrue(report["graph_chain_valid"])
            self.assertEqual(report["dangling_refs"], [])
            rt.close()

    def test_report_detects_dangling_after_graph_replacement(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, memory, graph, linked = self._setup(d)
            memory.write(execution_id="m-6", entry=memory_entry("e-1", refs=("node:clm-1",)))
            rt2 = GovernedRuntime(signing_key=KEY)
            empty_graph = GovernedEvidenceGraph(rt2, EvidenceGraphStore(Path(d) / "other.jsonl"))
            report = CrossLinkVerifier(memory, empty_graph).full_report()
            self.assertEqual(report["dangling_refs"], [{"entry_id": "e-1", "ref": "node:clm-1"}])
            rt2.close()
            rt.close()

    def test_report_detects_tampered_memory_chain(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, memory, graph, linked = self._setup(d)
            memory.write(execution_id="m-7", entry=memory_entry("e-1"))
            memory.write(execution_id="m-8", entry=memory_entry("e-2"))
            rt.close()
            path = Path(d) / "memory.jsonl"
            lines = path.read_text(encoding="utf-8").splitlines()
            path.write_text("\n".join([lines[0].replace('"c"', '"X"')] + lines[1:]) + "\n", encoding="utf-8")
            memory2 = GovernedCollectiveMemory(
                GovernedRuntime(signing_key=KEY), CollectiveMemoryStore(path))
            report = CrossLinkVerifier(memory2, graph).full_report()
            self.assertFalse(report["memory_chain_valid"])
            self.assertTrue(report["graph_chain_valid"])
            memory2.runtime.close() if hasattr(memory2, "runtime") else None

    def test_default_deny_returns_blocked_status(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt = GovernedRuntime(signing_key=KEY)
            memory = GovernedCollectiveMemory(rt, CollectiveMemoryStore(Path(d) / "memory.jsonl"))
            graph = GovernedEvidenceGraph(rt, EvidenceGraphStore(Path(d) / "graph.jsonl"))
            graph.allow_recording()
            graph.record_node(execution_id="g-2", subject_id="agent-1",
                              node=EvidenceNode(node_id="clm-1", kind="CLAIM",
                                                content="capital: paris", created_at=FIXED_TS))
            linked = GovernedLinkedMemory(memory, graph)
            result = linked.write_linked(
                execution_id="m-9", entry=memory_entry("e-1", refs=("node:clm-1",)))
            self.assertEqual(result["status"], "BLOCKED_BY_GATE")
            rt.close()


if __name__ == "__main__":
    unittest.main()
