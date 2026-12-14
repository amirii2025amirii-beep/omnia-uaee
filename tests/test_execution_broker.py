import unittest
from datetime import datetime, timezone

from omnia_dev_engine.trust_core_v1.authorization_gate import AuthorizationGate
from omnia_dev_engine.trust_core_v1.execution_broker import ExecutionBroker
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyEngine, PolicyRule
from omnia_dev_engine.trust_core_v1.universal_data_model import canonical_digest


def _ts() -> str:
    return datetime.now(timezone.utc).isoformat()


def _make() -> ExecutionBroker:
    policy = PolicyEngine()
    policy.add_rule(PolicyRule(
        rule_id="ALLOW-DEMO",
        action_type="DEMO_ACTION",
        risk_level="LOW",
        verdict="ALLOW",
        allowed_scopes=(),
        description="allow demo actions",
    ))
    return ExecutionBroker(auth_gate=AuthorizationGate(policy_engine=policy))


class TestExecutionBroker(unittest.TestCase):
    def test_denied_when_policy_denies(self):
        broker = _make()
        auth = broker.auth_gate.request_authorization(
            authorization_id="auth-1", action_id="a-1", subject_id="agent-1",
            action_type="UNKNOWN_ACTION", scope="demo", risk_level="LOW",
            requested_at=_ts(),
        )
        rec = broker.execute(
            execution_id="exec-1", authorization_id=auth.authorization_id,
            executor_kind="SIMULATED", arguments={"x": 1}, requested_at=_ts(),
        )
        self.assertEqual(rec.status, "BLOCKED_BY_GATE")
        self.assertTrue(rec.error_note.startswith("BLOCKED_BY_GATE:DENIED"))

    def test_executed_via_registered_executor(self):
        broker = _make()
        broker.register_executor("SIMULATED", lambda args: {"ok": True, "echo": args})
        auth = broker.auth_gate.request_authorization(
            authorization_id="auth-2", action_id="a-2", subject_id="agent-1",
            action_type="DEMO_ACTION", scope="demo", risk_level="LOW",
            requested_at=_ts(),
        )
        rec = broker.execute(
            execution_id="exec-2", authorization_id=auth.authorization_id,
            executor_kind="SIMULATED", arguments={"x": 1}, requested_at=_ts(),
        )
        self.assertEqual(rec.status, "EXECUTED")
        self.assertEqual(rec.output_digest, canonical_digest({"ok": True, "echo": {"x": 1}}))

    def test_unregistered_executor_never_runs(self):
        broker = _make()
        auth = broker.auth_gate.request_authorization(
            authorization_id="auth-3", action_id="a-3", subject_id="agent-1",
            action_type="DEMO_ACTION", scope="demo", risk_level="LOW",
            requested_at=_ts(),
        )
        rec = broker.execute(
            execution_id="exec-3", authorization_id=auth.authorization_id,
            executor_kind="MCP_CALL", arguments={"cmd": "ls"}, requested_at=_ts(),
        )
        self.assertEqual(rec.status, "BLOCKED_BY_GATE")
        self.assertTrue(rec.error_note.startswith("NO_REGISTERED_EXECUTOR"))

    def test_receipt_chain_is_linked(self):
        broker = _make()
        broker.register_executor("SIMULATED", lambda args: {"status": "ok"})
        for i in range(3):
            auth = broker.auth_gate.request_authorization(
                authorization_id=f"auth-c{i}", action_id=f"a-c{i}", subject_id="agent-1",
                action_type="DEMO_ACTION", scope="demo", risk_level="LOW",
                requested_at=_ts(),
            )
            broker.execute(
                execution_id=f"exec-c{i}", authorization_id=auth.authorization_id,
                executor_kind="SIMULATED", arguments={"i": i}, requested_at=_ts(),
            )
        self.assertTrue(broker.verify_chain())
        self.assertEqual(len(broker.receipts()), 3)


if __name__ == "__main__":
    unittest.main()
