import json
import tempfile
import unittest
from pathlib import Path

from omnia_dev_engine.trust_core_v1.command_allowlist import (
    CommandAllowlistStore,
    validate_binary_name,
)
from omnia_dev_engine.trust_core_v1.local_executor import LocalCommandExecutor
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY = b"dynamic-allowlist-test-key-00000000000"[:32]


class TestValidateBinaryName(unittest.TestCase):
    def test_rejects_bad_names(self) -> None:
        for bad in ("", "   ", "..", "../x", "/bin/sh", "a b", "a\tb"):
            with self.assertRaises(ValueError):
                validate_binary_name(bad)

    def test_accepts_plain_names(self) -> None:
        self.assertEqual(validate_binary_name(" python3 "), "python3")


class TestCommandAllowlistStore(unittest.TestCase):
    def test_save_load_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "allowlist.json"
            store = CommandAllowlistStore(path)
            store.save(["whoami", "ls"])
            self.assertEqual(store.load(), {"whoami", "ls"})
            self.assertEqual(json.loads(path.read_text())["version"], 1)

    def test_no_path_is_memory_only(self) -> None:
        store = CommandAllowlistStore(None)
        store.save(["ls"])
        self.assertEqual(store.load(), set())

    def test_corrupt_file_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "allowlist.json"
            path.write_text("not json", encoding="utf-8")
            with self.assertRaises(ValueError):
                CommandAllowlistStore(path).load()

    def test_atomic_write_leaves_no_tmp(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "allowlist.json"
            CommandAllowlistStore(path).save(["ls"])
            self.assertTrue(path.exists())
            self.assertEqual(list(Path(d).glob("*.tmp")), [])


class TestDynamicExecutor(unittest.TestCase):
    def test_allow_binary_enables_new_command(self) -> None:
        ex = LocalCommandExecutor(allowed_binaries=("ls",))
        with self.assertRaises(ValueError) as ctx:
            ex({"argv": ["whoami"]})
        self.assertIn("BINARY_NOT_ALLOWED", str(ctx.exception))
        ex.allow_binary("whoami")
        result = ex({"argv": ["whoami"]})
        self.assertEqual(result["exit_code"], 0)
        self.assertIn("whoami", ex.allowed_binaries())

    def test_persistence_across_instances(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "allowlist.json"
            ex1 = LocalCommandExecutor(allowlist_path=path)
            ex1.allow_binary("whoami")
            ex2 = LocalCommandExecutor(allowlist_path=path)
            self.assertIn("whoami", ex2.allowed_binaries())
            self.assertIn("ls", ex2.allowed_binaries())
            self.assertEqual(ex2({"argv": ["whoami"]})["exit_code"], 0)

    def test_governed_execution_with_newly_allowed_binary(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt = GovernedRuntime(db_path=str(Path(d) / "ledger.sqlite3"), signing_key=KEY)
            ex = LocalCommandExecutor(working_dir=".", allowlist_path=Path(d) / "allowlist.json")
            rt.register_executor("LOCAL_CMD", ex)
            rt.add_rule(PolicyRule(
                rule_id="ALLOW-LOCAL-READONLY", action_type="LOCAL_CMD", risk_level="LOW",
                verdict="ALLOW", allowed_scopes=(), description="allow local commands",
            ))
            rec = rt.execute(
                execution_id="cmd-1", subject_id="agent-1", action_type="LOCAL_CMD",
                scope="local", risk_level="LOW", executor_kind="LOCAL_CMD",
                arguments={"argv": ["whoami"]},
            )
            self.assertEqual(rec.status, "EXECUTION_FAILED")
            self.assertIn("BINARY_NOT_ALLOWED", rec.error_note)
            ex.allow_binary("whoami")
            rec2 = rt.execute(
                execution_id="cmd-2", subject_id="agent-1", action_type="LOCAL_CMD",
                scope="local", risk_level="LOW", executor_kind="LOCAL_CMD",
                arguments={"argv": ["whoami"]},
            )
            self.assertEqual(rec2.status, "EXECUTED")
            audit = rt.audit()
            self.assertTrue(audit["chain_valid"])
            self.assertTrue(audit["signatures_valid"])
            rt.close()


if __name__ == "__main__":
    unittest.main()
