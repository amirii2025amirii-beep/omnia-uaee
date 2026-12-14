from __future__ import annotations

import unittest

from omnia_dev_engine.trust_core_v1.evidence_graph import SQLiteEvidenceGraph
from omnia_dev_engine.trust_core_v1.provenance_engine import ProvenanceEngine, ProvenanceHop


class Phase8AndPhase9ProvenanceGraphTests(unittest.TestCase):
    def test_provenance_chain_and_digest_continuity(self) -> None:
        ts = "2026-12-09T19:00:00Z"
        prov = ProvenanceEngine()
        h1 = ProvenanceHop("hop-1", "ch-1", "SOURCE", "src-doc-1", ts, "0" * 64, "1" * 64)
        h2 = ProvenanceHop("hop-2", "ch-1", "AGENT", "ag-1", ts, "1" * 64, "2" * 64, parent_hop_id="hop-1")
        h3 = ProvenanceHop("hop-3", "ch-1", "CLAIM", "cl-1", ts, "2" * 64, "3" * 64, parent_hop_id="hop-2")
        prov.append_hop(h1)
        prov.append_hop(h2)
        prov.append_hop(h3)

        self.assertEqual(prov.trace_origin("ch-1").actor_or_entity_id, "src-doc-1")
        self.assertFalse(prov.has_unknown_origin("ch-1"))
        self.assertTrue(prov.verify_digest_continuity("ch-1"))

    def test_sqlite_evidence_graph_traversal_and_unknown_default(self) -> None:
        ts = "2026-12-09T19:05:00Z"
        graph = SQLiteEvidenceGraph(":memory:")
        try:
            graph.upsert_node("src-1", "Source", "Spec v1", ts, epistemic_state="OBSERVED")
            graph.upsert_node("ev-1", "Evidence", "Digest match", ts)
            graph.upsert_node("cl-1", "Claim", "Assertion A", ts)
            graph.add_edge("e-1", "src-1", "DERIVED_FROM", "ev-1", ts)
            graph.add_edge("e-2", "ev-1", "SUPPORTS", "cl-1", ts)

            self.assertEqual(graph.get_node("cl-1")["epistemic_state"], "UNKNOWN")
            self.assertEqual(graph.reachable_ancestors("cl-1"), ["ev-1", "src-1"])
        finally:
            graph.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
