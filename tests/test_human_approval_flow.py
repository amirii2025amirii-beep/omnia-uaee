import unittest

from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY = b"approval-flow-test-key-00000000000000"[:32]


def _runtime(review=True) -> GovernedRuntime:
    rt = GovernedRuntime(signing_key=KEY)
    rt.add_rule(PolicyRule(
        rule_id="REVIEW-DEMO" if review else "DENY-DEMO",
        action_type="SENSITIVE_ACTION", risk_level="HIGH",
        verdict="REVIEW" if review else "DENY",
        allowed_scopes=(), requires_human_approval=review,
        description="sensitive action needs human approval",
    ))
    rt.register_executor("SIMULATED", lambda args: {"ok": True})
    return rt


def _run(rt, execution_id):
    return rt.execute(
        execution_id=execution_id, subject_id="agent-1",
        action_type="SENSITIVE_ACTION", scope="sensitive", risk_level="HIGH",
        executor_kind="SIMULATED", arguments={"x": 1},
    )


class TestHumanApprovalFlow(unittest.TestCase):
    def test_review_blocks_then_approved_run_executes(self):
        rt = _runtime(review=True)
        rec1 = _run(rt, "s1")
        self.assertEqual(rec1.status, "BLOCKED_BY_GATE")
        self.assertTrue(rec1.error_note.endswith("PENDING_APPROVAL"))
        rt.approve("s1", approver_id="human-admin")
        rec2 = _run(rt, "s1")
        self.assertEqual(rec2.status, "EXECUTED")
        audit = rt.audit()
        self.assertEqual(audit["receipt_count"], 2)
        self.assertTrue(audit["chain_valid"])
        self.assertTrue(audit["signatures_valid"])
        rt.close()

    def test_denied_cannot_be_approved_or_run(self):
        rt = _runtime(review=False)
        rec = _run(rt, "s2")
        self.assertEqual(rec.status, "BLOCKED_BY_GATE")
        with self.assertRaises(ValueError):
            rt.approve("s2", approver_id="human-admin")
        rec2 = _run(rt, "s2")
        self.assertEqual(rec2.status, "BLOCKED_BY_GATE")
        rt.close()

    def test_unapproved_review_stays_blocked(self):
        rt = _runtime(review=True)
        rec = _run(rt, "s3")
        self.assertEqual(rec.status, "BLOCKED_BY_GATE")
        rt.close()


if __name__ == "__main__":
    unittest.main()
