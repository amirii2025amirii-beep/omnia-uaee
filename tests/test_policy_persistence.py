import json
import os
import tempfile
import unittest

from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.policy_persistence import PolicyFileStore
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY = b"policy-persist-test-key-00000000000000"[:32]


class TestPolicyPersistence(unittest.TestCase):
    def test_rules_survive_restart(self):
        fd, path = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        try:
            rt1 = GovernedRuntime(db_path=":memory:", signing_key=KEY, policy_path=path)
            rt1.add_rule(PolicyRule(
                rule_id="ALLOW-DEMO", action_type="DEMO_ACTION", risk_level="LOW",
                verdict="ALLOW", allowed_scopes=("demo",),
                description="allow demo actions",
            ))
            rt1.close()

            rt2 = GovernedRuntime(db_path=":memory:", signing_key=KEY, policy_path=path)
            rec = rt2.execute(
                execution_id="p1", subject_id="agent-1", action_type="DEMO_ACTION",
                scope="demo", risk_level="LOW", executor_kind="SIMULATED",
                arguments={"x": 1},
            )
            rt2.register_executor("SIMULATED", lambda args: {"ok": True})
            rec2 = rt2.execute(
                execution_id="p1", subject_id="agent-1", action_type="DEMO_ACTION",
                scope="demo", risk_level="LOW", executor_kind="SIMULATED",
                arguments={"x": 1},
            )
            self.assertEqual(rec2.status, "EXECUTED")
            rt2.close()
        finally:
            os.unlink(path)

    def test_tampered_rule_file_rejected(self):
        fd, path = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump({
                    "version": 1,
                    "rules": [{
                        "rule_id": "EVIL", "action_type": "ANY",
                        "risk_level": "LOW", "verdict": "TOTAL_ALLOW",
                    }],
                }, f)
            with self.assertRaises(ValueError):
                GovernedRuntime(db_path=":memory:", signing_key=KEY, policy_path=path)
        finally:
            os.unlink(path)

    def test_store_roundtrip_directly(self):
        fd, path = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        try:
            store = PolicyFileStore(path)
            from omnia_dev_engine.trust_core_v1.policy_engine import PolicyEngine
            engine = PolicyEngine()
            engine.add_rule(PolicyRule(
                rule_id="R1", action_type="A", risk_level="HIGH", verdict="REVIEW",
                allowed_scopes=(), requires_human_approval=True, description="d",
            ))
            store.save(engine)
            engine2 = PolicyEngine()
            self.assertEqual(store.load(engine2), 1)
            self.assertIn("R1", engine2._rules)
            self.assertEqual(engine2._rules["R1"].verdict, "REVIEW")
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
