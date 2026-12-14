from __future__ import annotations

import unittest

from omnia_dev_engine.trust_core_v1.integration_coordinator import TrustCoreV1Coordinator
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.universal_data_model import Action, Agent, Claim, Evidence, Source, Task


class Phase18AndPhase19ObservabilityIntegrationTests(unittest.TestCase):
    def test_integrated_step_produces_receipt_and_observability_snapshot(self) -> None:
        ts = "2026-12-09T20:15:00Z"
        coord = TrustCoreV1Coordinator(graph_db_path=":memory:")
        try:
            coord.policy_engine.add_rule(PolicyRule("r-1", "INSPECT_EVIDENCE", "LOW", "ALLOW", allowed_scopes=("AUDIT",)))
            ag = Agent("ag-1", "Inspector", "local", "qwen-test", "1.0", ts)
            tk = Task("tk-1", "Verify provenance step", ts, assigned_agent_id=ag.agent_id)
            act = Action("ac-1", tk.task_id, ag.agent_id, "INSPECT_EVIDENCE", ts)
            src = Source("src-1", "FILE", "local://spec.md", ts, "a" * 64)
            cl = Claim("cl-1", "Spec contains section 15", tk.task_id, ag.agent_id, ts, source_ids=(src.source_id,))
            ev = Evidence("ev-1", "HASH", "b" * 64, src.source_id, cl.claim_id, ts, ts)

            out = coord.record_end_to_end_step(ag, tk, act, src, cl, ev, "chain-1", "AUDIT", "LOW", "rcp-1", ts)
            self.assertEqual(out["authorization"], "AUTHORIZED")
            self.assertEqual(out["validation_status"], "PENDING_INDEPENDENT_REVIEW")
            self.assertFalse(out["verified"])

            snap = coord.observability.build_snapshot()
            self.assertEqual(snap["counts"]["claims"], 1)
            self.assertEqual(snap["counts"]["unknown_claims"], 1)
            self.assertFalse(snap["verified"])
            self.assertIn("OMNIA TRUST CORE V1", coord.observability.render_text_report())
        finally:
            coord.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
