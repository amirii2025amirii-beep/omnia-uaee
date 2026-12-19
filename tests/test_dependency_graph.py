from omnia_dev_engine.trust_core_v1.governed_evidence_graph import EvidenceNode
from omnia_dev_engine.trust_core_v1.governed_evidence_graph import (
    EvidenceGraphStore,
    GovernedEvidenceGraph,
)
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime
from omnia_dev_engine.trust_core_v1.temporal_freshness import (
    FRESH,
    STALE,
    UNPARSEABLE,
    UNKNOWN,
    EvidenceFreshnessValidator,
    FreshnessPolicy,
    parse_timestamp,
)
import json
import tempfile
import unittest
from pathlib import Path

from omnia_dev_engine.trust_core_v1.graph_topology import (
    UNKNOWN_DEPTH,
    DependencyGraphValidator,
)

FIXED_TS = "2026-01-01T00:00:00+00:00"
KEY = b"dependency-graph-test-key-000001"[:32]


def _node(nid, kind, content, refs=()):
    return EvidenceNode(node_id=nid, kind=kind, content=content,
                        created_at=FIXED_TS, refs=tuple(refs))


def _setup(d):
    rt = GovernedRuntime(signing_key=KEY)
    store = EvidenceGraphStore(Path(d) / "graph.jsonl")
    graph = GovernedEvidenceGraph(rt, store)
    graph.allow_recording()
    return rt, graph, store


def _rec(graph, eid, nid, kind, content, refs=()):
    graph.record_node(execution_id=eid, subject_id="agent-1",
                      node=_node(nid, kind, content, refs))


def _close(rt):
    if hasattr(rt, "close"):
        rt.close()


class TestDependencyGraph(unittest.TestCase):
    def test_chain_topology(self):
        with tempfile.TemporaryDirectory() as d:
            rt, graph, _store = _setup(d)
            _rec(graph, "p-1", "src-1", "SOURCE", "doc")
            _rec(graph, "p-2", "evd-1", "EVIDENCE", "q", refs=("src-1",))
            _rec(graph, "p-3", "clm-1", "CLAIM", "c", refs=("evd-1",))
            rep = DependencyGraphValidator(graph).report()
            self.assertEqual(rep["nodes"], 3)
            self.assertEqual(rep["edges"], 2)
            self.assertEqual(rep["roots"], ["src-1"])
            self.assertTrue(rep["acyclic"])
            self.assertEqual(rep["cycles"], [])
            self.assertEqual(rep["max_depth"], 2)
            self.assertTrue(rep["chain_valid"])
            _close(rt)

    def test_depth_with_multiple_deps(self):
        with tempfile.TemporaryDirectory() as d:
            rt, graph, _store = _setup(d)
            _rec(graph, "p-1", "src-1", "SOURCE", "doc")
            _rec(graph, "p-2", "evd-1", "EVIDENCE", "q", refs=("src-1",))
            _rec(graph, "p-3", "clm-1", "CLAIM", "c", refs=("evd-1", "src-1"))
            v = DependencyGraphValidator(graph)
            self.assertEqual(v.depth_of("src-1"), 0)
            self.assertEqual(v.depth_of("evd-1"), 1)
            self.assertEqual(v.depth_of("clm-1"), 2)
            _close(rt)

    def test_standalone_node_is_root(self):
        with tempfile.TemporaryDirectory() as d:
            rt, graph, _store = _setup(d)
            _rec(graph, "p-1", "clm-1", "CLAIM", "c")
            rep = DependencyGraphValidator(graph).report()
            self.assertEqual(rep["roots"], ["clm-1"])
            self.assertEqual(rep["max_depth"], 0)
            _close(rt)

    def test_unknown_depth(self):
        with tempfile.TemporaryDirectory() as d:
            rt, graph, _store = _setup(d)
            v = DependencyGraphValidator(graph)
            self.assertEqual(v.depth_of("nope"), UNKNOWN_DEPTH)
            _close(rt)

    def test_narrow_scope(self):
        with tempfile.TemporaryDirectory() as d:
            rt, graph, _store = _setup(d)
            _rec(graph, "p-1", "src-1", "SOURCE", "doc")
            _rec(graph, "p-2", "evd-1", "EVIDENCE", "q", refs=("src-1",))
            _rec(graph, "p-3", "clm-1", "CLAIM", "c", refs=("evd-1", "src-1"))
            rep = DependencyGraphValidator(graph, checked_kinds=("CLAIM",)).report()
            self.assertEqual(rep["nodes"], 1)
            self.assertEqual(rep["edges"], 0)
            self.assertEqual(rep["roots"], ["clm-1"])
            _close(rt)

    def test_cycle_detected_after_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            rt, graph, _store = _setup(d)
            _rec(graph, "p-1", "src-1", "SOURCE", "doc")
            _rec(graph, "p-2", "clm-1", "CLAIM", "c", refs=("src-1",))
            path = Path(d) / "graph.jsonl"
            lines = path.read_text(encoding="utf-8").splitlines()
            out = []
            for line in lines:
                obj = json.loads(line)
                node = obj.get("node")
                if isinstance(node, dict) and node.get("node_id") == "src-1":
                    node["refs"] = ["clm-1"]
                out.append(json.dumps(obj))
            path.write_text("\n".join(out) + "\n", encoding="utf-8")
            _close(rt)
            rt2 = GovernedRuntime(signing_key=KEY)
            graph2 = GovernedEvidenceGraph(rt2, EvidenceGraphStore(path))
            rep = DependencyGraphValidator(graph2).report()
            self.assertFalse(rep["acyclic"])
            self.assertEqual(rep["cycles"], [["clm-1", "src-1"]])
            _close(rt2)

    def test_chain_valid_false_after_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            rt, graph, _store = _setup(d)
            _rec(graph, "p-1", "clm-1", "CLAIM", "deployed")
            path = Path(d) / "graph.jsonl"
            text = path.read_text(encoding="utf-8")
            path.write_text(text.replace("deployed", "deployeD", 1), encoding="utf-8")
            _close(rt)
            rt2 = GovernedRuntime(signing_key=KEY)
            graph2 = GovernedEvidenceGraph(rt2, EvidenceGraphStore(path))
            rep = DependencyGraphValidator(graph2).report()
            self.assertFalse(rep["chain_valid"])
            _close(rt2)


if __name__ == "__main__":
    unittest.main()
