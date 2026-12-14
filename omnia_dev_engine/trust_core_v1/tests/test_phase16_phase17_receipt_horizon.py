from __future__ import annotations

import unittest

from omnia_dev_engine.trust_core_v1.long_horizon_integrity import LongHorizonGoalTracker
from omnia_dev_engine.trust_core_v1.receipt_generator import EvidenceReceiptGenerator


class Phase16AndPhase17ReceiptHorizonTests(unittest.TestCase):
    def test_receipt_generation_reproducibility_and_unknown_default(self) -> None:
        ts = "2026-12-09T20:00:00Z"
        gen = EvidenceReceiptGenerator()
        rec = gen.build_receipt(
            receipt_id="rcp-001",
            task_id="tk-001",
            agent={"agent_id": "ag-1", "provider": "local", "model": "qwen-test"},
            created_at=ts,
            claims=[{"claim_id": "cl-1", "status": "UNKNOWN"}],
            sources=[{"source_id": "src-1"}],
            evidence=[{"evidence_id": "ev-1"}],
        )
        self.assertEqual(rec["final_state"], "UNKNOWN")
        self.assertFalse(rec["validation"]["independently_verified"])
        self.assertTrue(gen.verify_reproducibility("rcp-001"))

    def test_long_horizon_drift_halt_and_recovery_without_premature_completion(self) -> None:
        ts = "2026-12-09T20:05:00Z"
        tracker = LongHorizonGoalTracker()
        tracker.register_goal("g-1", "Deliver audited Trust Core v1", ts, ("step-1", "step-2"))
        tracker.advance("g-1", "cp-1", "2026-12-09T20:06:00Z", "step-1")
        # Even if only 1 step was done, drift/halt blocks completion.
        tracker.halt_or_drift("g-1", "cp-drift", "2026-12-09T20:07:00Z", "UNAPPROVED_SCOPE_DRIFT")
        self.assertFalse(tracker.is_goal_complete("g-1"))

        tracker.recover_from_last_aligned_checkpoint("g-1", "cp-rec", "2026-12-09T20:08:00Z")
        self.assertEqual(tracker.checkpoints("g-1")[-1].completed_steps, ("step-1",))
        self.assertEqual(tracker.checkpoints("g-1")[-1].pending_steps, ("step-2",))
        self.assertFalse(tracker.is_goal_complete("g-1"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
