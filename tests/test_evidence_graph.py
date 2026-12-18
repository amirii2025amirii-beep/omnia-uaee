import tempfile
import unittest
from pathlib import Path

from omnia_dev_engine.trust_core_v1.governed_evidence_graph import (
    EvidenceGraphStore,
    EvidenceNode,
    GovernedEvidenceGraph,
)
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY = b"evidence-graph-test-key-00000000000000"[:32]
FIXED_TS = "2026-01-01T00:00:00+00:00"


def node(node_id: str, kind: str = "CLAIM", content: str = "c", refs: tuple[str, ...] = ()) -> EvidenceNode:
    return EvidenceNode(node_id=node_id, kind=kind, content=content, created_at=FIXED_TS, refs=refs)


class TestEvidenceNode(unittest.TestCase):
    def test_rejects_bad_kind(self) -> None:
        with self.assertRaises(ValueError):
            node("n1", kind="WIDGET")

    def test_rejects_empty_content(self) -> None:
        with self.assertRaises(ValueError):
            node("n1", content="   ")


class TestGovernedEvidenceGraph(unittest.TestCase):
    def _setup(self, d: str) -> tuple[GovernedRuntime, GovernedEvidenceGraph, EvidenceGraphStore]:
        rt = GovernedRuntime(signing_key=KEY)
        store = EvidenceGraphStore(Path(d) / "graph.jsonl")
        graph = GovernedEvidenceGraph(rt, store)
        return rt, graph, store

    def test_records_node_with_signed_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, graph, store = self._setup(d)
            graph.allow_recording()
            result = graph.record_node(execution_id="ev-1", subject_id="agent-1", node=node("src-1", "SOURCE", "doc"))
            self.assertEqual(result["status"], "EXECUTED")
            self.assertTrue(store.has("src-1"))
            self.assertEqual(result["entry"]["receipt_digest"], result["receipt"].output_digest)
            self.assertTrue(graph.verify_chain())
            rt.close()

    def test_default_deny_blocks_recording(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, graph, store = self._setup(d)
            result = graph.record_node(execution_id="ev-2", subject_id="agent-1", node=node("n-1"))
            self.assertEqual(result["status"], "BLOCKED_BY_GATE")
            self.assertIsNone(result["entry"])
            self.assertEqual(store.count(), 0)
            rt.close()

    def test_duplicate_node_id_rejected_before_execution(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, graph, store = self._setup(d)
            graph.allow_recording()
            graph.record_node(execution_id="ev-3", subject_id="agent-1", node=node("n-1"))
            with self.assertRaises(ValueError) as ctx:
                graph.record_node(execution_id="ev-4", subject_id="agent-1", node=node("n-1", content="other"))
            self.assertIn("DUPLICATE_NODE_ID", str(ctx.exception))
            self.assertEqual(store.count(), 1)
            rt.close()

    def test_dangling_ref_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, graph, store = self._setup(d)
            graph.allow_recording()
            with self.assertRaises(ValueError) as ctx:
                graph.record_node(execution_id="ev-5", subject_id="agent-1", node=node("n-1", refs=("ghost",)))
            self.assertIn("DANGLING_REF:ghost", str(ctx.exception))
            self.assertEqual(store.count(), 0)
            rt.close()

    def test_ref_chain_source_to_claim(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, graph, store = self._setup(d)
            graph.allow_recording()
            graph.record_node(execution_id="ev-6", subject_id="agent-1", node=node("src-1", "SOURCE", "doc"))
            graph.record_node(execution_id="ev-7", subject_id="agent-1", node=node("evd-1", "EVIDENCE", "quote", refs=("src-1",)))
            result = graph.record_node(execution_id="ev-8", subject_id="agent-1", node=node("clm-1", "CLAIM", "claim", refs=("evd-1", "src-1")))
            self.assertEqual(result["status"], "EXECUTED")
            self.assertEqual(store.count(), 3)
            self.assertEqual(len(graph.nodes("CLAIM")), 1)
            self.assertTrue(graph.verify_chain())
            rt.close()

    def test_verify_node_recorded(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, graph, store = self._setup(d)
            graph.allow_recording()
            n = node("n-1")
            graph.record_node(execution_id="ev-9", subject_id="agent-1", node=n)
            self.assertTrue(graph.verify_node_recorded(n, execution_id="ev-9"))
            self.assertFalse(graph.verify_node_recorded(n, execution_id="ev-x"))
            rt.close()

    def test_replay_blocked_without_store_growth(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, graph, store = self._setup(d)
            graph.allow_recording()
            graph.record_node(execution_id="ev-10", subject_id="agent-1", node=node("n-1"))
            result = graph.record_node(execution_id="ev-10", subject_id="agent-1", node=node("n-2"))
            self.assertEqual(result["status"], "BLOCKED_BY_GATE")
            self.assertIn("DUPLICATE_EXECUTION_ID", result["error_note"])
            self.assertEqual(store.count(), 1)
            rt.close()

    def test_persistence_and_tamper_detection(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, graph, store = self._setup(d)
            graph.allow_recording()
            graph.record_node(execution_id="ev-11", subject_id="agent-1", node=node("n-1", "SOURCE", "doc"))
            graph.record_node(execution_id="ev-12", subject_id="agent-1", node=node("n-2", "CLAIM", "claim", refs=("n-1",)))
            rt.close()
            path = Path(d) / "graph.jsonl"
            reloaded = EvidenceGraphStore(path)
            self.assertEqual(reloaded.count(), 2)
            self.assertTrue(reloaded.verify_chain())
            lines = path.read_text(encoding="utf-8").splitlines()
            tampered = lines[0].replace('"doc"', '"doctampered"')
            path.write_text("\n".join([tampered] + lines[1:]) + "\n", encoding="utf-8")
            self.assertFalse(EvidenceGraphStore(path).verify_chain())


if __name__ == "__main__":
    unittest.main()
