import os
import tempfile
import threading
import unittest

from omnia_dev_engine.trust_core_v1.governance_proxy import GovernanceProxy
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule


def _configure(rt):
    rt.add_rule(PolicyRule(
        rule_id="ALLOW-PLAN-STEP-SIMULATED",
        action_type="PLAN_STEP",
        risk_level="LOW",
        verdict="ALLOW",
        allowed_scopes=("plan-execution",),
        requires_human_approval=False,
    ))
    rt.register_executor("SIMULATED", lambda args: {
        "status": "SIMULATED_NO_LIVE_EXEC",
        "description": str(args.get("description", "")),
    })


def _kw(execution_id):
    return dict(
        execution_id=execution_id, subject_id="omnia-test",
        action_type="PLAN_STEP", scope="plan-execution",
        risk_level="LOW", executor_kind="SIMULATED",
        arguments={"description": execution_id},
    )


class TestGovernanceProxy(unittest.TestCase):
    def setUp(self):
        fd, self.db = tempfile.mkstemp(suffix=".sqlite3")
        os.close(fd)
        os.unlink(self.db)
        self.proxy = None

    def tearDown(self):
        if self.proxy is not None:
            self.proxy.close()
        for suffix in ("", "-wal", "-shm"):
            p = self.db + suffix
            if os.path.exists(p):
                os.unlink(p)

    def _proxy(self, configure=_configure):
        self.proxy = GovernanceProxy(self.db, configure)
        return self.proxy

    def test_execute_returns_governed_receipt(self):
        rec = self._proxy().execute(**_kw("gp-1"))
        self.assertEqual(rec.status, "EXECUTED")
        self.assertTrue(rec.receipt_hash)
        self.assertTrue(rec.signature)

    def test_audit_reflects_receipts_and_chain(self):
        px = self._proxy()
        for i in range(3):
            px.execute(**_kw(f"gp-a{i}"))
        audit = px.audit()
        self.assertEqual(audit["receipt_count"], 3)
        self.assertTrue(audit["chain_valid"])
        self.assertTrue(audit["signatures_valid"])
        self.assertTrue(audit["ledger_readable"])

    def test_denied_action_never_reaches_executor(self):
        px = self._proxy()
        kw = _kw("gp-denied")
        kw["scope"] = "somewhere-else"
        rec = px.execute(**kw)
        self.assertEqual(rec.status, "BLOCKED_BY_GATE")

    def test_handler_exception_becomes_failed_receipt_thread_survives(self):
        def bad_configure(rt):
            rt.add_rule(PolicyRule(
                rule_id="ALLOW-PLAN-STEP-SIMULATED",
                action_type="PLAN_STEP",
                risk_level="LOW",
                verdict="ALLOW",
                allowed_scopes=("plan-execution",),
                requires_human_approval=False,
            ))
            rt.register_executor("SIMULATED", lambda args: 1 / 0)
        px = self._proxy(bad_configure)
        rec = px.execute(**_kw("gp-c"))
        self.assertEqual(rec.status, "EXECUTION_FAILED")
        self.assertIn("EXECUTION_ERROR:ZeroDivisionError", rec.error_note)
        # the governance thread must have survived the handler exception and
        # keep serving (the failing handler is still registered on purpose):
        rec2 = px.execute(**_kw("gp-c2"))
        self.assertEqual(rec2.status, "EXECUTION_FAILED")
        audit = px.audit()
        self.assertEqual(audit["receipt_count"], 2)

    def test_configure_failure_serves_error_fail_closed(self):
        def boom(rt):
            raise RuntimeError("CONFIGURE_BOOM")
        px = self._proxy(boom)
        with self.assertRaises(RuntimeError):
            px.execute(**_kw("gp-d"))
        with self.assertRaises(RuntimeError):
            px.audit()
        px.close()  # must not hang, must not raise

    def test_concurrent_callers_serialized_chain_intact(self):
        px = self._proxy()
        n = 8
        barrier = threading.Barrier(n)
        results = [None] * n
        errors = [None] * n

        def worker(i):
            try:
                barrier.wait(timeout=5)
                results[i] = px.execute(**_kw(f"gp-p{i}"))
            except BaseException as exc:
                errors[i] = exc

        threads = [threading.Thread(target=worker, args=(i,))
                   for i in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)
        self.assertEqual(errors, [None] * n)
        self.assertTrue(all(r is not None and r.status == "EXECUTED"
                            for r in results))
        audit = px.audit()
        self.assertEqual(audit["receipt_count"], n)
        self.assertTrue(audit["chain_valid"])
        self.assertTrue(audit["signatures_valid"])


if __name__ == "__main__":
    unittest.main()
