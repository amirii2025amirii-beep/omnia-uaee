import tempfile
import unittest
from pathlib import Path

from omnia_dev_engine.trust_core_v1.claim_conflict_scanner import (
    ClaimConflictScanner,
    parse_key_value,
)
from omnia_dev_engine.trust_core_v1.governed_evidence_graph import (
    EvidenceGraphStore,
    EvidenceNode,
    GovernedEvidenceGraph,
)
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY = b"claim-conflict-scanner-key-00000000000"[:32]
FIXED_TS = "2026-01-01T00:00:00+00:00"


def record_claim(graph, execution_id, node_id, content) -> dict:
    return graph.record_node(
        execution_id=execution_id, subject_id="agent-1",
        node=EvidenceNode(node_id=node_id, kind="CLAIM", content=content, created_at=FIXED_TS),
    )


class TestParseKeyValue(unittest.TestCase):
    def test_parses_simple(self) -> None:
        self.assertEqual(parse_key_value("Capital: Paris"), ("capital", "paris"))

    def test_unparseable_returns_none(self) -> None:
        self.assertIsNone(parse_key_value("no colon here"))
        self.assertIsNone(parse_key_value(": empty key"))
        self.assertIsNone(parse_key_value("empty value:  "))


class TestClaimConflictScanner(unittest.TestCase):
    def _setup(self, d: str, allow: bool = True):
        rt = GovernedRuntime(signing_key=KEY)
        store = EvidenceGraphStore(Path(d) / "graph.jsonl")
        graph = GovernedEvidenceGraph(rt, store)
        if allow:
            graph.allow_recording()
        return rt, graph, ClaimConflictScanner(graph)

    def test_case_and_whitespace_insensitive_conflict(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, graph, scanner = self._setup(d)
            record_claim(graph, "c-1", "clm-1", "Capital: Paris")
            conflicts = scanner.scan_against_existing("capital:    LYON", "clm-2")
            self.assertEqual(len(conflicts), 1)
            self.assertEqual(conflicts[0].key, "capital")
            rt.close()

    def test_same_value_is_not_conflict(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, graph, scanner = self._setup(d)
            record_claim(graph, "c-1", "clm-1", "Capital: Paris")
            self.assertEqual(scanner.scan_against_existing("capital: Paris", "clm-2"), [])
            rt.close()

    def test_unparseable_claims_are_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, graph, scanner = self._setup(d)
            record_claim(graph, "c-1", "clm-1", "freeform thought without colon")
            self.assertEqual(scanner.scan_against_existing("also freeform", "clm-2"), [])
            rt.close()

    def test_scan_skips_self_node(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, graph, scanner = self._setup(d)
            record_claim(graph, "c-1", "clm-1", "Capital: Paris")
            self.assertEqual(scanner.scan_against_existing("Capital: Lyon", "clm-1"), [])
            rt.close()

    def test_end_to_end_conflict_recorded_with_signature(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, graph, scanner = self._setup(d)
            record_claim(graph, "c-1", "clm-1", "Capital: Paris")
            record_claim(graph, "c-2", "clm-2", "Capital: Canberra")
            conflicts = scanner.scan_against_existing("Capital: Canberra", "clm-2")
            result = scanner.record_conflicts(
                execution_id="scan-1", subject_id="scanner-1",
                conflicts=conflicts, detected_at=FIXED_TS,
            )
            self.assertEqual(len(result["recorded"]), 1)
            self.assertEqual(result["recorded"][0]["status"], "EXECUTED")
            conflict_id = result["recorded"][0]["conflict_id"]
            self.assertTrue(graph.has(conflict_id))
            self.assertEqual(graph.count(), 3)
            self.assertTrue(graph.verify_chain())
            entry = graph.nodes("CONFLICT")[0]
            self.assertIn("clm-1", entry["node"]["refs"])
            self.assertIn("clm-2", entry["node"]["refs"])
            rt.close()

    def test_rerun_records_no_duplicates(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, graph, scanner = self._setup(d)
            record_claim(graph, "c-1", "clm-1", "Capital: Paris")
            record_claim(graph, "c-2", "clm-2", "Capital: Canberra")
            conflicts = scanner.scan_against_existing("Capital: Canberra", "clm-2")
            scanner.record_conflicts(execution_id="s-1", subject_id="s", conflicts=conflicts, detected_at=FIXED_TS)
            again = scanner.record_conflicts(execution_id="s-2", subject_id="s", conflicts=conflicts, detected_at=FIXED_TS)
            self.assertEqual(again["recorded"], [])
            self.assertEqual(graph.count(), 3)
            rt.close()

    def test_blocked_policy_records_blocked_status(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, graph, scanner = self._setup(d)
            record_claim(graph, "c-1", "clm-1", "Capital: Paris")
            record_claim(graph, "c-2", "clm-2", "Capital: Canberra")
            rt.close()
            rt2 = GovernedRuntime(signing_key=KEY)
            graph2 = GovernedEvidenceGraph(rt2, EvidenceGraphStore(Path(d) / "graph.jsonl"))
            scanner2 = ClaimConflictScanner(graph2)
            conflicts = scanner2.scan_against_existing("Capital: Canberra", "clm-2")
            result = scanner2.record_conflicts(
                execution_id="s-3", subject_id="s",
                conflicts=conflicts, detected_at=FIXED_TS,
            )
            self.assertEqual(result["recorded"][0]["status"], "BLOCKED_BY_GATE")
            self.assertFalse(graph2.has(result["recorded"][0]["conflict_id"]))
            rt2.close()


if __name__ == "__main__":
    unittest.main()
