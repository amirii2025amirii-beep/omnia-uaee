from omnia_dev_engine.trust_core_v1.governed_evidence_graph import EvidenceNode
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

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

KEY = b"temporal-freshness-test-key-000000"[:32]
NOW = datetime(2026, 6, 1, 12, 0, 0, tzinfo=timezone.utc)
FRESH_TS = "2026-06-01T11:30:00+00:00"
OLD_TS = "2026-01-01T00:00:00+00:00"


def policy(max_age_seconds: int = 3600) -> FreshnessPolicy:
    return FreshnessPolicy(max_age_seconds=max_age_seconds, clock=lambda: NOW)


def _record(graph, execution_id: str, node_id: str, kind: str, content: str, created_at: str):
    node = EvidenceNode(
        node_id=node_id,
        kind=kind,
        content=content,
        created_at=created_at,
        refs=(),
    )
    return graph.record_node(
        execution_id=execution_id,
        subject_id="agent-1",
        node=node,
    )


class TestPolicyAndParsing(unittest.TestCase):
    def test_policy_rejects_non_positive(self) -> None:
        with self.assertRaises(ValueError):
            FreshnessPolicy(max_age_seconds=0, clock=lambda: NOW)

    def test_parse_timestamp_variants(self) -> None:
        self.assertIsNotNone(parse_timestamp("2026-06-01T11:30:00Z"))
        self.assertIsNotNone(parse_timestamp("2026-06-01T11:30:00+00:00"))
        self.assertIsNotNone(parse_timestamp("2026-06-01T11:30:00"))
        self.assertIsNone(parse_timestamp("not-a-date"))
        self.assertIsNone(parse_timestamp(""))


class TestEvidenceFreshnessValidator(unittest.TestCase):
    def _setup(self, d: str):
        rt = GovernedRuntime(signing_key=KEY)
        store = EvidenceGraphStore(Path(d) / "graph.jsonl")
        graph = GovernedEvidenceGraph(rt, store)
        graph.allow_recording()
        return rt, graph, store

    def test_fresh_graph_reports_zero_stale(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, graph, store = self._setup(d)
            _record(graph, "g-1", "n-1", "CLAIM", "status: deployed", FRESH_TS)
            report = EvidenceFreshnessValidator(graph, policy()).report()
            self.assertEqual(report["checked"], 1)
            self.assertEqual(report["stale_count"], 0)
            self.assertEqual(report["unparseable"], [])
            self.assertTrue(report["chain_valid"])
            rt.close()

    def test_stale_node_detected(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, graph, store = self._setup(d)
            _record(graph, "g-2", "n-1", "CLAIM", "status: old", OLD_TS)
            _record(graph, "g-3", "n-2", "EVIDENCE", "log line", FRESH_TS)
            report = EvidenceFreshnessValidator(graph, policy()).report()
            self.assertEqual(report["checked"], 2)
            self.assertEqual(report["stale_count"], 1)
            self.assertEqual(report["stale"][0]["node_id"], "n-1")
            self.assertGreater(report["stale"][0]["age_seconds"], 3600)
            rt.close()

    def test_unparseable_listed_not_counted_stale(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, graph, store = self._setup(d)
            _record(graph, "g-4", "n-1", "CLAIM", "bad clock", "not-a-date")
            report = EvidenceFreshnessValidator(graph, policy()).report()
            self.assertEqual(report["stale_count"], 0)
            self.assertEqual(len(report["unparseable"]), 1)
            self.assertEqual(report["unparseable"][0]["node_id"], "n-1")
            rt.close()

    def test_is_fresh_statuses(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, graph, store = self._setup(d)
            _record(graph, "g-5", "n-1", "CLAIM", "fresh claim", FRESH_TS)
            _record(graph, "g-6", "n-2", "CLAIM", "stale claim", OLD_TS)
            validator = EvidenceFreshnessValidator(graph, policy())
            self.assertEqual(validator.is_fresh("n-1"), FRESH)
            self.assertEqual(validator.is_fresh("n-2"), STALE)
            self.assertEqual(validator.is_fresh("missing"), UNKNOWN)
            rt.close()

    def test_report_reads_without_writing(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, graph, store = self._setup(d)
            _record(graph, "g-7", "n-1", "CLAIM", "status: deployed", FRESH_TS)
            before = store.count()
            EvidenceFreshnessValidator(graph, policy()).report()
            self.assertEqual(store.count(), before)
            rt.close()

    def test_chain_valid_flows_through(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, graph, store = self._setup(d)
            _record(graph, "g-8", "n-1", "CLAIM", "status: deployed", FRESH_TS)
            rt.close()
            path = Path(d) / "graph.jsonl"
            lines = path.read_text(encoding="utf-8").splitlines()
            tampered = lines[0].replace("deployed", "hacked")
            path.write_text("\n".join([tampered] + lines[1:]) + "\n", encoding="utf-8")
            reloaded_graph = GovernedEvidenceGraph(
                GovernedRuntime(signing_key=KEY), EvidenceGraphStore(path),
            )
            report = EvidenceFreshnessValidator(reloaded_graph, policy()).report()
            self.assertFalse(report["chain_valid"])
            reloaded_graph._runtime.close() if hasattr(reloaded_graph, "_runtime") else None

    def test_only_checked_kinds_counted(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, graph, store = self._setup(d)
            _record(graph, "g-9", "n-1", "CLAIM", "a: b", FRESH_TS)
            _record(graph, "g-10", "n-2", "SOURCE", "doc", FRESH_TS)
            report = EvidenceFreshnessValidator(graph, policy()).report()
            self.assertEqual(report["checked"], 2)
            rt.close()


if __name__ == "__main__":
    unittest.main()
