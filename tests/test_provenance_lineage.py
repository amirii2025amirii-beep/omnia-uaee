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
import tempfile
import unittest
from pathlib import Path

from omnia_dev_engine.trust_core_v1.provenance_lineage import (
    DANGLING_REF,
    KIND_MISMATCH,
    LINEAGE_OK,
    UNKNOWN,
    ProvenanceLineageValidator,
)

FIXED_TS = "2026-01-01T00:00:00+00:00"
KEY = b"provenance-lineage-test-key-0001"[:32]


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


class TestProvenanceReport(unittest.TestCase):
    def test_green_lineage_report(self):
        with tempfile.TemporaryDirectory() as d:
            rt, graph, _store = _setup(d)
            _rec(graph, "p-1", "src-1", "SOURCE", "doc")
            _rec(graph, "p-2", "evd-1", "EVIDENCE", "quote", refs=("src-1",))
            _rec(graph, "p-3", "clm-1", "CLAIM", "service up", refs=("evd-1", "src-1"))
            rep = ProvenanceLineageValidator(graph).report()
            self.assertEqual(rep["checked"], 3)
            self.assertEqual(rep["claims"], 1)
            self.assertEqual(rep["ok_claims"], 1)
            self.assertEqual(rep["dangling"], [])
            self.assertEqual(rep["kind_mismatch"], [])
            self.assertEqual(rep["orphans"], [])
            self.assertTrue(rep["chain_valid"])
            _close(rt)

    def test_write_rejects_dangling_ref(self):
        with tempfile.TemporaryDirectory() as d:
            rt, graph, _store = _setup(d)
            _rec(graph, "p-1", "clm-1", "CLAIM", "c")
            with self.assertRaises(ValueError):
                _rec(graph, "p-2", "clm-2", "CLAIM", "d", refs=("ghost",))
            _close(rt)

    def test_dangling_ref_detected_in_narrow_scope(self):
        with tempfile.TemporaryDirectory() as d:
            rt, graph, _store = _setup(d)
            _rec(graph, "p-1", "src-1", "SOURCE", "doc")
            _rec(graph, "p-2", "clm-1", "CLAIM", "c", refs=("src-1",))
            narrow = ProvenanceLineageValidator(graph, checked_kinds=("CLAIM",))
            rep = narrow.report()
            self.assertEqual(len(rep["dangling"]), 1)
            self.assertEqual(rep["dangling"][0]["node_id"], "clm-1")
            self.assertEqual(rep["dangling"][0]["missing"], ["src-1"])
            self.assertEqual(rep["ok_claims"], 0)
            full = ProvenanceLineageValidator(graph).report()
            self.assertEqual(full["ok_claims"], 1)
            self.assertEqual(full["dangling"], [])
            _close(rt)

    def test_kind_mismatch_detected(self):
        with tempfile.TemporaryDirectory() as d:
            rt, graph, _store = _setup(d)
            _rec(graph, "p-1", "clm-1", "CLAIM", "a")
            _rec(graph, "p-2", "clm-2", "CLAIM", "b", refs=("clm-1",))
            rep = ProvenanceLineageValidator(graph).report()
            self.assertEqual(len(rep["kind_mismatch"]), 1)
            self.assertEqual(rep["kind_mismatch"][0]["node_id"], "clm-2")
            self.assertEqual(rep["ok_claims"], 1)
            _close(rt)

    def test_orphans_listed(self):
        with tempfile.TemporaryDirectory() as d:
            rt, graph, _store = _setup(d)
            _rec(graph, "p-1", "src-1", "SOURCE", "doc")
            _rec(graph, "p-2", "evd-1", "EVIDENCE", "q")
            _rec(graph, "p-3", "clm-1", "CLAIM", "c", refs=("src-1",))
            rep = ProvenanceLineageValidator(graph).report()
            self.assertEqual(rep["orphans"], [{"node_id": "evd-1", "kind": "EVIDENCE"}])
            self.assertEqual(rep["ok_claims"], 1)
            _close(rt)

    def test_checked_kinds_filter_scope(self):
        with tempfile.TemporaryDirectory() as d:
            rt, graph, _store = _setup(d)
            _rec(graph, "p-1", "src-1", "SOURCE", "doc")
            _rec(graph, "p-2", "evd-1", "EVIDENCE", "q", refs=("src-1",))
            _rec(graph, "p-3", "clm-1", "CLAIM", "c", refs=("evd-1", "src-1"))
            rep = ProvenanceLineageValidator(graph, checked_kinds=("CLAIM",)).report()
            self.assertEqual(rep["checked"], 1)
            self.assertEqual(rep["claims"], 1)
            self.assertEqual(rep["ok_claims"], 0)
            self.assertEqual(rep["dangling"][0]["missing"], ["evd-1", "src-1"])
            full = ProvenanceLineageValidator(graph).report()
            self.assertEqual(full["ok_claims"], 1)
            _close(rt)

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
            rep = ProvenanceLineageValidator(graph2).report()
            self.assertFalse(rep["chain_valid"])
            _close(rt2)


class TestLineageStatus(unittest.TestCase):
    def test_statuses(self):
        with tempfile.TemporaryDirectory() as d:
            rt, graph, _store = _setup(d)
            _rec(graph, "p-1", "src-1", "SOURCE", "doc")
            _rec(graph, "p-2", "evd-1", "EVIDENCE", "q", refs=("src-1",))
            _rec(graph, "p-3", "clm-1", "CLAIM", "c", refs=("evd-1",))
            _rec(graph, "p-4", "clm-3", "CLAIM", "e", refs=("clm-1",))
            v = ProvenanceLineageValidator(graph)
            self.assertEqual(v.lineage_status("clm-1"), LINEAGE_OK)
            self.assertEqual(v.lineage_status("clm-3"), KIND_MISMATCH)
            self.assertEqual(v.lineage_status("nope"), UNKNOWN)
            narrow = ProvenanceLineageValidator(graph, checked_kinds=("CLAIM",))
            self.assertEqual(narrow.lineage_status("clm-1"), DANGLING_REF)
            _close(rt)


if __name__ == "__main__":
    unittest.main()
