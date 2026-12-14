from __future__ import annotations

import unittest

from omnia_dev_engine.trust_core_v1.research_swarm import (
    ResearchSwarmCoordinator,
    SubQuestion,
    SwarmFinding,
)


class Phase23ResearchSwarmTests(unittest.TestCase):
    def test_swarm_decomposition_lineage_and_no_unbacked_support(self) -> None:
        ts = "2026-12-09T21:10:00Z"
        swarm = ResearchSwarmCoordinator()
        swarm.register_main_question("q-main", "How do provenance graphs prevent silent drift?")
        swarm.add_subquestion(SubQuestion("sq-1", "q-main", "Check digest continuity", ts))
        swarm.add_subquestion(SubQuestion("sq-2", "q-main", "Check unlinked claim", ts))

        f_backed = SwarmFinding(
            finding_id="f-1",
            subquestion_id="sq-1",
            researcher_agent_id="res-a",
            validator_agent_id="val-x",
            summary="Hash chain detects hop mismatch",
            recorded_at=ts,
            source_ids=("src-1",),
            evidence_ids=("ev-1",),
            verdict="EVIDENCED_SUPPORT",
            provenance_chain_id="chain-1",
        )
        # Missing source/evidence must fall back to UNKNOWN rather than EVIDENCED_SUPPORT.
        f_unbacked = SwarmFinding(
            finding_id="f-2",
            subquestion_id="sq-2",
            researcher_agent_id="res-b",
            validator_agent_id="val-y",
            summary="Unbacked hypothesis",
            recorded_at=ts,
            source_ids=(),
            evidence_ids=(),
            verdict="EVIDENCED_SUPPORT",
        )

        swarm.record_finding(f_backed)
        swarm.record_finding(f_unbacked)

        fused = swarm.fuse_research("q-main")
        self.assertEqual(fused["findings_count"], 2)
        self.assertFalse(fused["verified"])
        lineage = fused["lineage"]
        self.assertIsInstance(lineage, list)
        self.assertEqual(lineage[0]["verdict"], "EVIDENCED_SUPPORT")
        self.assertEqual(lineage[1]["verdict"], "UNKNOWN")


if __name__ == "__main__":
    unittest.main(verbosity=2)
