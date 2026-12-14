from __future__ import annotations

import unittest

from omnia_dev_engine.trust_core_v1.authorization_gate import AuthorizationGate
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyEngine, PolicyRule


class Phase14AndPhase15PolicyAuthTests(unittest.TestCase):
    def test_default_deny_review_approval_and_execution_gate(self) -> None:
        ts = "2026-12-09T19:45:00Z"
        pol = PolicyEngine()
        pol.add_rule(PolicyRule("r-read", "READ_EVIDENCE", "LOW", "ALLOW", allowed_scopes=("AUDIT_READ",)))
        pol.add_rule(PolicyRule("r-write", "WRITE_REPORT", "HIGH", "REVIEW", allowed_scopes=("AUDIT_WRITE",)))

        gate = AuthorizationGate(pol)

        # Unmatched action defaults to DENIED.
        denied = gate.request_authorization("auth-1", "act-1", "ag-1", "DELETE_DATA", "ANY", "CRITICAL", ts)
        self.assertEqual(denied.decision, "DENIED")
        self.assertFalse(gate.can_execute("auth-1"))

        # Allowed action is AUTHORIZED immediately.
        allowed = gate.request_authorization("auth-2", "act-2", "ag-1", "READ_EVIDENCE", "AUDIT_READ", "LOW", ts)
        self.assertEqual(allowed.decision, "AUTHORIZED")
        self.assertTrue(gate.can_execute("auth-2"))

        # REVIEW verdict enters PENDING_APPROVAL and blocks execution until human approval.
        pending = gate.request_authorization("auth-3", "act-3", "ag-1", "WRITE_REPORT", "AUDIT_WRITE", "HIGH", ts)
        self.assertEqual(pending.decision, "PENDING_APPROVAL")
        self.assertFalse(gate.can_execute("auth-3"))

        approved = gate.approve_pending("auth-3", "reviewer-01", "2026-12-09T19:46:00Z")
        self.assertEqual(approved.decision, "AUTHORIZED")
        self.assertEqual(approved.approver_id, "reviewer-01")
        self.assertTrue(gate.can_execute("auth-3"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
