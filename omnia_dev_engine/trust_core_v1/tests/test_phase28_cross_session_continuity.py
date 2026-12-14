from __future__ import annotations

import unittest

from omnia_dev_engine.trust_core_v1.cross_session_continuity import (
    CrossSessionContinuityManager,
    SessionContinuitySnapshot,
)


class Phase28CrossSessionContinuityTests(unittest.TestCase):
    def test_cross_session_resume_preserves_state_and_keeps_unverified(self) -> None:
        mgr = CrossSessionContinuityManager()
        s1 = SessionContinuitySnapshot(
            session_id="sess-01",
            parent_session_id=None,
            started_at="2026-12-09T22:00:00Z",
            closed_at="2026-12-09T22:10:00Z",
            open_claim_ids=("cl-101", "cl-102"),
            active_goal_ids=("goal-platform-v1",),
            policy_decision_ids=("pol-dec-01",),
            state_summary={"claims_status": "UNKNOWN"},
        )
        mgr.record_snapshot(s1)
        self.assertTrue(mgr.verify_snapshot_digest("sess-01"))

        resumed = mgr.resume_from_session("sess-01", "sess-02", "2026-12-09T22:15:00Z")
        self.assertEqual(resumed["parent_session_id"], "sess-01")
        self.assertEqual(resumed["open_claim_ids"], ["cl-101", "cl-102"])
        self.assertEqual(resumed["active_goal_ids"], ["goal-platform-v1"])
        self.assertEqual(resumed["policy_decision_ids"], ["pol-dec-01"])
        self.assertFalse(resumed["verified"])
        self.assertEqual(mgr.session_chain(), ("sess-01", "sess-02"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
