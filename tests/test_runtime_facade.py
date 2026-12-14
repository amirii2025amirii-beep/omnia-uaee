import os
import tempfile
import unittest

from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY = b"integration-test-key-0000000000000000"[:32]


def _runtime(db_path=":memory:") -> GovernedRuntime:
    rt = GovernedRuntime(db_path=db_path, signing_key=KEY)
    rt.add_rule(PolicyRule(
        rule_id="ALLOW-DEMO", action_type="DEMO_ACTION", risk_level="LOW",
        verdict="ALLOW", allowed_scopes=(), description="allow demo actions",
    ))
    rt.register_executor("SIMULATED", lambda args: {"ok": True, "echo": args})
    return rt


class TestGovernedRuntime(unittest.TestCase):
    def test_end_to_end_allowed_flow(self):
        rt = _runtime()
        rec = rt.execute(
            execution_id="e1", subject_id="agent-1", action_type="DEMO_ACTION",
            scope="demo", risk_level="LOW", executor_kind="SIMULATED",
            arguments={"x": 1},
        )
        self.assertEqual(rec.status, "EXECUTED")
        audit = rt.audit()
        self.assertEqual(audit["receipt_count"], 1)
        self.assertTrue(audit["chain_valid"])
        self.assertTrue(audit["signatures_valid"])
        rt.close()

    def test_denied_flow_is_recorded(self):
        rt = _runtime()
        rec = rt.execute(
            execution_id="e2", subject_id="agent-1", action_type="UNKNOWN_ACTION",
            scope="demo", risk_level="LOW", executor_kind="SIMULATED",
            arguments={"x": 1},
        )
        self.assertEqual(rec.status, "BLOCKED_BY_GATE")
        self.assertEqual(rt.audit()["receipt_count"], 1)
        rt.close()

    def test_audit_detects_tampering(self):
        rt = _runtime()
        rt.execute(
            execution_id="e3", subject_id="agent-1", action_type="DEMO_ACTION",
            scope="demo", risk_level="LOW", executor_kind="SIMULATED",
            arguments={"x": 1},
        )
        rt.ledger._conn.execute("UPDATE receipts SET error_note = 'TAMPERED'")
        rt.ledger._conn.commit()
        audit = rt.audit()
        self.assertFalse(audit["ledger_readable"])
        self.assertFalse(audit["chain_valid"])
        rt.close()

    def test_persistence_across_restart(self):
        fd, path = tempfile.mkstemp(suffix=".sqlite3")
        os.close(fd)
        try:
            rt1 = _runtime(path)
            rt1.execute(
                execution_id="e4", subject_id="agent-1", action_type="DEMO_ACTION",
                scope="demo", risk_level="LOW", executor_kind="SIMULATED",
                arguments={"x": 1},
            )
            rt1.close()

            rt2 = GovernedRuntime(db_path=path, signing_key=KEY)
            audit = rt2.audit()
            self.assertEqual(audit["receipt_count"], 1)
            self.assertTrue(audit["chain_valid"])
            self.assertTrue(audit["signatures_valid"])
            rt2.close()
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
