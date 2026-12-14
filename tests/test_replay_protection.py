import os
import tempfile
import unittest

from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY = b"replay-protection-test-key-0000000000"[:32]


def _runtime(db_path=":memory:") -> GovernedRuntime:
    rt = GovernedRuntime(db_path=db_path, signing_key=KEY)
    rt.add_rule(PolicyRule(
        rule_id="ALLOW-DEMO", action_type="DEMO_ACTION", risk_level="LOW",
        verdict="ALLOW", allowed_scopes=(), description="allow demo actions",
    ))
    rt.register_executor("SIMULATED", lambda args: {"ok": True})
    return rt


def _run(rt, execution_id):
    return rt.execute(
        execution_id=execution_id, subject_id="agent-1", action_type="DEMO_ACTION",
        scope="demo", risk_level="LOW", executor_kind="SIMULATED", arguments={"x": 1},
    )


class TestReplayProtection(unittest.TestCase):
    def test_same_execution_id_cannot_execute_twice(self):
        rt = _runtime()
        rec1 = _run(rt, "r1")
        self.assertEqual(rec1.status, "EXECUTED")
        rec2 = _run(rt, "r1")
        self.assertEqual(rec2.status, "BLOCKED_BY_GATE")
        self.assertEqual(rec2.error_note, "DUPLICATE_EXECUTION_ID")
        self.assertEqual(rt.audit()["receipt_count"], 2)
        self.assertTrue(rt.audit()["chain_valid"])
        rt.close()

    def test_different_ids_execute_normally(self):
        rt = _runtime()
        self.assertEqual(_run(rt, "r2").status, "EXECUTED")
        self.assertEqual(_run(rt, "r3").status, "EXECUTED")
        rt.close()

    def test_replay_blocked_after_restart(self):
        fd, path = tempfile.mkstemp(suffix=".sqlite3")
        os.close(fd)
        try:
            rt1 = _runtime(path)
            self.assertEqual(_run(rt1, "r4").status, "EXECUTED")
            rt1.close()

            rt2 = _runtime(path)
            rec = _run(rt2, "r4")
            self.assertEqual(rec.status, "BLOCKED_BY_GATE")
            self.assertEqual(rec.error_note, "DUPLICATE_EXECUTION_ID")
            self.assertTrue(rt2.audit()["chain_valid"])
            rt2.close()
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
