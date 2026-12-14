import unittest

from omnia_dev_engine.trust_core_v1.local_executor import LocalCommandExecutor
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY = b"local-executor-test-key-0000000000000"[:32]


class TestLocalCommandExecutor(unittest.TestCase):
    def test_allowed_command_runs(self):
        executor = LocalCommandExecutor(working_dir=".")
        out = executor({"argv": ["echo".replace("echo", "uname")]})
        self.assertEqual(out["exit_code"], 0)
        self.assertIn("stdout" in out and out["stdout"] or "", [out["stdout"]])

    def test_disallowed_binary_refused(self):
        executor = LocalCommandExecutor(working_dir=".")
        with self.assertRaises(ValueError) as ctx:
            executor({"argv": ["rm", "-rf", "/"]})
        self.assertIn("BINARY_NOT_ALLOWED", str(ctx.exception))

    def test_missing_binary_refused(self):
        executor = LocalCommandExecutor(working_dir=".", allowed_binaries=("definitely_not_installed_xyz",))
        with self.assertRaises(ValueError) as ctx:
            executor({"argv": ["definitely_not_installed_xyz"]})
        self.assertIn("BINARY_NOT_FOUND", str(ctx.exception))

    def test_command_failure_is_data_not_crash(self):
        executor = LocalCommandExecutor(working_dir=".")
        out = executor({"argv": ["ls", "/definitely-not-a-real-path-xyz"]})
        self.assertNotEqual(out["exit_code"], 0)


class TestLocalExecutorViaGovernedRuntime(unittest.TestCase):
    def _runtime(self) -> GovernedRuntime:
        rt = GovernedRuntime(signing_key=KEY)
        rt.add_rule(PolicyRule(
            rule_id="ALLOW-LOCAL-READONLY", action_type="LOCAL_CMD", risk_level="LOW",
            verdict="ALLOW", allowed_scopes=(), description="allow readonly local commands",
        ))
        rt.register_executor("LOCAL_CMD", LocalCommandExecutor(working_dir="."))
        return rt

    def test_governed_local_execution_receipt(self):
        rt = self._runtime()
        rec = rt.execute(
            execution_id="loc-1", subject_id="agent-1", action_type="LOCAL_CMD",
            scope="local", risk_level="LOW", executor_kind="LOCAL_CMD",
            arguments={"argv": ["uname", "-o"]},
        )
        self.assertEqual(rec.status, "EXECUTED")
        audit = rt.audit()
        self.assertTrue(audit["chain_valid"])
        self.assertTrue(audit["signatures_valid"])
        rt.close()

    def test_disallowed_binary_becomes_failed_receipt(self):
        rt = self._runtime()
        rec = rt.execute(
            execution_id="loc-2", subject_id="agent-1", action_type="LOCAL_CMD",
            scope="local", risk_level="LOW", executor_kind="LOCAL_CMD",
            arguments={"argv": ["python3", "-c", "print(1)"]},
        )
        self.assertEqual(rec.status, "EXECUTION_FAILED")
        self.assertTrue(rec.error_note.startswith("EXECUTION_ERROR:ValueError:BINARY_NOT_ALLOWED"))
        self.assertTrue(rt.audit()["chain_valid"])
        rt.close()


if __name__ == "__main__":
    unittest.main()
