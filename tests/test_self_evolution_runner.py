import os
import sqlite3
import tempfile
import unittest

from omnia_dev_engine.trust_core_v1.governance_proxy import GovernanceProxy
from omnia_dev_engine.trust_core_v1.independent_attestator import (
    IndependentAttestator,
)
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner
from omnia_dev_engine.trust_core_v1.self_evolution import (
    SelfEvolutionCycle,
    SelfEvolutionError,
    verify_snapshot,
)
from omnia_dev_engine.trust_core_v1.self_evolution_runner import (
    SelfEvolutionRunner,
)


def _approve_yes(_req):
    return "APPROVED"


def _approve_no(_req):
    return "DENIED"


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


class TestSelfEvolutionRunner(unittest.TestCase):
    def setUp(self):
        self.key = b"r" * 32
        self.signer = ReceiptSigner(self.key)
        fd, self.db = tempfile.mkstemp(suffix=".sqlite3")
        os.close(fd)
        os.unlink(self.db)
        self.proxy = None
        self.paths = [self.db]

    def tearDown(self):
        if self.proxy is not None:
            self.proxy.close()
        for p in self.paths:
            if os.path.exists(p):
                os.unlink(p)

    def _proxy(self):
        self.proxy = GovernanceProxy(self.db, _configure,
                                     signing_key=self.key)
        return self.proxy

    def _handlers(self, proxy):
        def discover(_prev):
            return {"signals": ["drift:policy-coverage"], "n": 1}

        def propose(_prev):
            return {"proposal": "add SIMULATED regression step", "risk": "LOW"}

        def plan(_prev):
            return {"plan_id": "se-001", "steps": ["s1"]}

        def execute(_prev):
            rec = proxy.execute(
                execution_id="se-001-s1", subject_id="self-evolution",
                action_type="PLAN_STEP", scope="plan-execution",
                risk_level="LOW", executor_kind="SIMULATED",
                arguments={"description": "governed step"},
            )
            return {"execution_id": rec.execution_id, "status": rec.status,
                    "receipt_hash": rec.receipt_hash}

        def evaluate(_prev):
            return {"verdict": "PASS", "checks": ["receipt-signed"]}

        def audit(_prev):
            return {"audit": "independent-of-executor", "input": "attestation"}

        return {"DISCOVER": discover, "PROPOSE": propose,
                "GOVERNED_PLAN": plan, "EXECUTE": execute,
                "EVALUATE": evaluate, "POST_DEPLOYMENT_AUDIT": audit}

    def _cycle(self, approval=_approve_yes):
        return SelfEvolutionCycle(cycle_id="se-cyc", signer=self.signer,
                                  code_version="v0.5", approval_gate=approval)

    def _runner(self, cycle, proxy, **kw):
        attestator = kw.pop("attestator",
                            IndependentAttestator(self.db, self.signer))
        return SelfEvolutionRunner(
            cycle=cycle, handlers=self._handlers(proxy),
            attestator=attestator, approval_ref=kw.pop("approval_ref", "HR-1"),
            **kw)

    def test_full_end_to_end_completed(self):
        proxy = self._proxy()
        cycle = self._cycle()
        res = self._runner(cycle, proxy).run()
        self.assertEqual(res["status"], "COMPLETED", res)
        self.assertTrue(res["completed"])
        self.assertEqual(res["transition_count"], 7)
        ex = res["stage_results"]["EXECUTE"]["artifact"]
        self.assertEqual(ex["status"], "EXECUTED")
        self.assertTrue(ex["receipt_hash"])
        att = res["stage_results"]["ATTEST"]["artifact"]
        self.assertTrue(att["attested"])
        self.assertEqual(att["receipt_count"], 1)
        self.assertEqual(res["stage_results"]["POST_DEPLOYMENT_AUDIT"]
                         ["artifact"]["audit"], "independent-of-executor")
        v = cycle.verify_chain()
        self.assertTrue(v["chain_valid"])
        self.assertTrue(v["signatures_valid"])
        v2 = verify_snapshot(cycle.snapshot(), self.signer)
        self.assertTrue(v2["chain_valid"])

    def test_tampered_ledger_fails_attestation_halts(self):
        proxy = self._proxy()
        cycle = self._cycle()
        handlers = self._handlers(proxy)
        base_execute = handlers["EXECUTE"]

        def evil_execute(prev):
            artifact = base_execute(prev)  # governed execution is fine...
            conn = sqlite3.connect(self.db)
            conn.execute(                  # ...then the executor tampers it
                "UPDATE receipts SET signature=replace(signature, "
                "substr(signature,1,2), 'ff')")
            conn.commit()
            conn.close()
            return artifact

        handlers["EXECUTE"] = evil_execute
        runner = SelfEvolutionRunner(
            cycle=cycle, handlers=handlers,
            attestator=IndependentAttestator(self.db, self.signer),
            approval_ref="HR-1")
        res = runner.run()
        self.assertEqual(res["status"], "HALTED")
        self.assertEqual(res["failed_stage"], "ATTEST")
        self.assertIn("ATTESTATION_FAILED", res["fail_reason"])
        self.assertTrue(res["halted"])
        self.assertEqual(res["transition_count"], 6)  # 5 PASS + 1 FAIL halt receipt

    def test_approval_denied_halts_before_execute(self):
        proxy = self._proxy()
        cycle = self._cycle(approval=_approve_no)
        res = self._runner(cycle, proxy).run()
        self.assertEqual(res["status"], "HALTED")
        self.assertEqual(res["failed_stage"], "EXECUTE")
        self.assertIn("APPROVAL_DENIED", res["fail_reason"])
        self.assertNotIn("EXECUTE", res["stage_results"])
        self.assertEqual(res["transition_count"], 4)  # 3 PASS + 1 FAIL halt receipt

    def test_denied_approval_produces_no_proxy_effect(self):
        # Phase 88 regression: the approval gate is pre-flighted BEFORE
        # the EXECUTE handler, so a DENIED approval must leave the
        # governed ledger completely untouched (no real effect).
        proxy = self._proxy()
        cycle = self._cycle(approval=_approve_no)
        res = self._runner(cycle, proxy).run()
        self.assertEqual(res["status"], "HALTED")
        self.assertEqual(res["failed_stage"], "EXECUTE")
        self.assertIn("APPROVAL_DENIED", res["fail_reason"])
        audit = proxy.audit()
        self.assertEqual(audit["receipt_count"], 0)
        self.assertTrue(audit["chain_valid"])

    def test_missing_execute_handler_halts(self):
        proxy = self._proxy()
        cycle = self._cycle()
        handlers = self._handlers(proxy)
        del handlers["EXECUTE"]
        res = SelfEvolutionRunner(cycle=cycle, handlers=handlers,
                                  attestator=IndependentAttestator(
                                      self.db, self.signer),
                                  approval_ref="HR-1").run()
        self.assertEqual(res["status"], "HALTED")
        self.assertEqual(res["failed_stage"], "EXECUTE")
        self.assertIn("EXECUTE_STAGE_HANDLER_REQUIRED", res["fail_reason"])
        self.assertTrue(cycle.status()["halted"])
        with self.assertRaises(SelfEvolutionError):
            cycle.transition(actor_id="x", input_digest="i",
                             output_digest="o", validation="PASS")

    def test_stage_exception_halts_cycle(self):
        proxy = self._proxy()
        cycle = self._cycle()
        handlers = self._handlers(proxy)

        def boom(_prev):
            raise ValueError("bad-discovery")

        handlers["DISCOVER"] = boom
        res = SelfEvolutionRunner(cycle=cycle, handlers=handlers,
                                  attestator=IndependentAttestator(
                                      self.db, self.signer),
                                  approval_ref="HR-1").run()
        self.assertEqual(res["status"], "HALTED")
        self.assertEqual(res["failed_stage"], "DISCOVER")
        self.assertIn("STAGE_ERROR:ValueError:bad-discovery",
                      res["fail_reason"])
        self.assertTrue(cycle.status()["halted"])

    def test_constructor_errors(self):
        cycle = self._cycle()
        with self.assertRaises(ValueError):
            SelfEvolutionRunner(cycle="not-a-cycle")
        with self.assertRaises(ValueError):
            SelfEvolutionRunner(cycle=cycle, actors={"NOPE": "a"})
        with self.assertRaises(ValueError):
            SelfEvolutionRunner(cycle=cycle, handlers={"NOPE": lambda p: {}})
        with self.assertRaises(ValueError):
            SelfEvolutionRunner(cycle=cycle, handlers={"DISCOVER": "nope"})
        with self.assertRaises(ValueError):
            SelfEvolutionRunner(cycle=cycle, attestator="no-attest-method")


if __name__ == "__main__":
    unittest.main()
