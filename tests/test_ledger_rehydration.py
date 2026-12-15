import tempfile
import unittest
from pathlib import Path

from omnia_dev_engine.trust_core_v1.authorization_gate import AuthorizationGate
from omnia_dev_engine.trust_core_v1.execution_broker import ExecutionBroker, ExecutionReceipt
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyEngine, PolicyRule
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY = b"ledger-rehydration-test-key-0000000000"[:32]
FIXED_TS = "2026-01-01T00:00:00+00:00"


def _rule() -> PolicyRule:
    return PolicyRule(
        rule_id="ALLOW-TEST", action_type="TEST:ACTION", risk_level="LOW",
        verdict="ALLOW", allowed_scopes=(), description="test",
    )


class TestLedgerRehydration(unittest.TestCase):
    def test_append_continues_chain_after_restart(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            db = str(Path(d) / "ledger.sqlite3")
            rt1 = GovernedRuntime(db_path=db, signing_key=KEY)
            rt1.register_executor("SIMULATED", lambda args: {"text": "ok"})
            rt1.add_rule(_rule())
            rec1 = rt1.execute(
                execution_id="e-1", subject_id="agent-1", action_type="TEST:ACTION",
                scope="test", risk_level="LOW", executor_kind="SIMULATED",
                arguments={"q": 1},
            )
            self.assertEqual(rec1.status, "EXECUTED")
            rt1.close()

            rt2 = GovernedRuntime(db_path=db, signing_key=KEY)
            rt2.register_executor("SIMULATED", lambda args: {"text": "ok"})
            rt2.add_rule(_rule())
            rec2 = rt2.execute(
                execution_id="e-2", subject_id="agent-1", action_type="TEST:ACTION",
                scope="test", risk_level="LOW", executor_kind="SIMULATED",
                arguments={"q": 2},
            )
            self.assertEqual(rec2.status, "EXECUTED")
            self.assertNotEqual(rec2.prev_receipt_hash, "")
            audit = rt2.audit()
            self.assertEqual(audit["receipt_count"], 2)
            self.assertTrue(audit["chain_valid"])
            self.assertTrue(audit["signatures_valid"])
            rt2.close()

    def test_replay_still_blocked_after_restart(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            db = str(Path(d) / "ledger.sqlite3")
            rt1 = GovernedRuntime(db_path=db, signing_key=KEY)
            rt1.register_executor("SIMULATED", lambda args: {"text": "ok"})
            rt1.add_rule(_rule())
            rt1.execute(
                execution_id="e-1", subject_id="agent-1", action_type="TEST:ACTION",
                scope="test", risk_level="LOW", executor_kind="SIMULATED",
                arguments={"q": 1},
            )
            rt1.close()

            rt2 = GovernedRuntime(db_path=db, signing_key=KEY)
            replay = rt2.execute(
                execution_id="e-1", subject_id="agent-1", action_type="TEST:ACTION",
                scope="test", risk_level="LOW", executor_kind="SIMULATED",
                arguments={"q": 1},
            )
            self.assertEqual(replay.status, "BLOCKED_BY_GATE")
            self.assertIn("DUPLICATE_EXECUTION_ID", replay.error_note or "")
            audit = rt2.audit()
            self.assertEqual(audit["receipt_count"], 2)
            self.assertTrue(audit["chain_valid"])
            rt2.close()

    def test_broker_rehydrate_rejects_broken_chain(self) -> None:
        broker = ExecutionBroker(auth_gate=AuthorizationGate(policy_engine=PolicyEngine()))
        base = dict(
            executor_kind="SIMULATED", status="BLOCKED_BY_GATE",
            requested_at=FIXED_TS, input_digest="d" * 64, error_note="x",
        )
        rec1 = ExecutionReceipt(execution_id="e1", authorization_id="a1", prev_receipt_hash="", **base)
        rec2 = ExecutionReceipt(execution_id="e2", authorization_id="a2", prev_receipt_hash="wrong", **base)
        with self.assertRaises(ValueError) as ctx:
            broker.rehydrate_chain([rec1, rec2])
        self.assertIn("PERSISTED_CHAIN_BROKEN", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
