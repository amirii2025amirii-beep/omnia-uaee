import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY = b"governance-report-test-key-0000000000"[:32]
ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "governance_report.py"


def _make_ledger(path: str) -> None:
    rt = GovernedRuntime(db_path=path, signing_key=KEY)
    rt.add_rule(PolicyRule(
        rule_id="ALLOW-DEMO", action_type="DEMO_ACTION", risk_level="LOW",
        verdict="ALLOW", allowed_scopes=(), description="allow demo actions",
    ))
    rt.register_executor("SIMULATED", lambda args: {"ok": True})
    rt.execute(
        execution_id="ok-1", subject_id="agent-1", action_type="DEMO_ACTION",
        scope="demo", risk_level="LOW", executor_kind="SIMULATED", arguments={"x": 1},
    )
    rt.execute(
        execution_id="bad-1", subject_id="agent-1", action_type="UNKNOWN",
        scope="demo", risk_level="LOW", executor_kind="SIMULATED", arguments={"x": 2},
    )
    rt.close()


def _run_cli(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True, text=True, cwd=str(ROOT), timeout=60,
    )


class TestGovernanceReportCLI(unittest.TestCase):
    def test_healthy_ledger_report_exits_zero(self):
        fd, db = tempfile.mkstemp(suffix=".sqlite3")
        os.close(fd)
        try:
            _make_ledger(db)
            proc = _run_cli(["--db", db, "--json"])
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            report = json.loads(proc.stdout)
            self.assertEqual(report["receipt_count"], 2)
            self.assertEqual(report["status_counts"].get("EXECUTED"), 1)
            self.assertEqual(report["status_counts"].get("BLOCKED_BY_GATE"), 1)
            self.assertTrue(report["audit"]["chain_valid"])
            self.assertEqual(len(report["policy_rules"]), 1)
        finally:
            os.unlink(db)

    def test_tampered_ledger_report_exits_one(self):
        fd, db = tempfile.mkstemp(suffix=".sqlite3")
        os.close(fd)
        try:
            _make_ledger(db)
            conn = sqlite3.connect(db)
            conn.execute("UPDATE receipts SET error_note = 'TAMPERED'")
            conn.commit()
            conn.close()
            proc = _run_cli(["--db", db, "--json"])
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            report = json.loads(proc.stdout)
            self.assertFalse(report["audit"]["ledger_readable"])
        finally:
            os.unlink(db)

    def test_human_readable_output_contains_summary(self):
        fd, db = tempfile.mkstemp(suffix=".sqlite3")
        os.close(fd)
        try:
            _make_ledger(db)
            proc = _run_cli(["--db", db])
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("Chain valid: True", proc.stdout)
            self.assertIn("ALLOW-DEMO", proc.stdout)
        finally:
            os.unlink(db)


if __name__ == "__main__":
    unittest.main()
