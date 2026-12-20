import os
import sqlite3
import tempfile
import unittest

from omnia_dev_engine.trust_core_v1.compensation import (
    COMPENSATION_STAGES,
    CompensationCycle,
    CompensationError,
    CompensationRegistry,
    verify_compensation_snapshot,
)
from omnia_dev_engine.trust_core_v1.governance_proxy import GovernanceProxy
from omnia_dev_engine.trust_core_v1.independent_attestator import (
    IndependentAttestator,
)
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner
from omnia_dev_engine.trust_core_v1.universal_data_model import (
    canonical_digest,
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


def _failing_configure(rt):
    rt.add_rule(PolicyRule(
        rule_id="ALLOW-PLAN-STEP-SIMULATED",
        action_type="PLAN_STEP",
        risk_level="LOW",
        verdict="ALLOW",
        allowed_scopes=("plan-execution",),
        requires_human_approval=False,
    ))
    rt.register_executor("SIMULATED", lambda args: 1 / 0)


def _kw(execution_id, scope="plan-execution"):
    return dict(
        execution_id=execution_id, subject_id="omnia-test",
        action_type="PLAN_STEP", scope=scope,
        risk_level="LOW", executor_kind="SIMULATED",
        arguments={"description": execution_id},
    )


class TestCompensation(unittest.TestCase):
    def setUp(self):
        self.key = b"c" * 32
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

    def _proxy(self, configure=_configure):
        self.proxy = GovernanceProxy(self.db, configure,
                                     signing_key=self.key)
        return self.proxy

    def _registry(self):
        return CompensationRegistry(self.db, self.signer)

    def _executed(self, eid="se-001-s1"):
        rec = self._proxy().execute(**_kw(eid))
        self.assertEqual(rec.status, "EXECUTED")
        return rec

    def _stage_handlers(self, cycle, registry, target_hash, executed):
        def h_identify(_prev):
            return {"target": target_hash, "reversible": True}

        def h_propose(prev):
            return {"plan": f"reverse {prev['target'][:12]}"}

        def h_plan(prev):
            return {"steps": ["undo:" + prev["plan"]]}

        def h_execute(prev):
            rec = registry.record(
                cycle_id=cycle.status()["cycle_id"],
                target_receipt_hash=target_hash,
                reversible=True, actor_id="compensator",
                input_digest=canonical_digest(prev),
                output_digest=executed["receipt_hash"],
                code_version="v0.5-p88", approval_ref="HR-C1",
            )
            return {"compensation_hash": rec.receipt_hash,
                    "reversible": rec.reversible}

        def h_verify(prev):
            ok = (registry.is_compensated(target_hash)
                  and registry.verify_chain()["chain_valid"])
            if not ok:
                raise ValueError("REVERSAL_NOT_VERIFIED")
            return {"verified": True, "compensation": prev}

        def h_attest(_prev):
            report = IndependentAttestator(self.db, self.signer).attest()
            return report

        def h_audit(prev):
            return {"audit": "compensation-audited", "input": prev,
                    "based_on_executor_claim": False}

        return {
            "IDENTIFY": h_identify,
            "PROPOSE_COMPENSATION": h_propose,
            "GOVERNED_COMPENSATION_PLAN": h_plan,
            "EXECUTE_COMPENSATION": h_execute,
            "VERIFY_REVERSAL": h_verify,
            "ATTEST": h_attest,
            "AUDIT": h_audit,
        }

    def _run_compensation_cycle(self, registry, target_hash, executed,
                                approval_gate=_approve_yes):
        cycle = CompensationCycle(
            cycle_id="comp-cycle-1", signer=self.signer,
            code_version="v0.5-p88", approval_gate=approval_gate)
        handlers = self._stage_handlers(cycle, registry, target_hash,
                                        executed)
        actors = {
            "IDENTIFY": "observer",
            "PROPOSE_COMPENSATION": "planner",
            "GOVERNED_COMPENSATION_PLAN": "planner",
            "EXECUTE_COMPENSATION": "compensator",
            "VERIFY_REVERSAL": "verifier",
            "ATTEST": "independent-attestator",
            "AUDIT": "auditor",
        }
        prev_out = {}
        for stage in COMPENSATION_STAGES:
            if stage == "EXECUTE_COMPENSATION":
                # I-5: gate BEFORE the handler — a denied approval must
                # never precede a recorded compensation link.
                cycle.ensure_approved(actor_id=actors[stage],
                                      approval_ref="HR-C1")
            out = handlers[stage](prev_out)
            cycle.transition(
                actor_id=actors[stage],
                input_digest=canonical_digest(
                    {"stage": stage, "in": True}),
                output_digest=canonical_digest(out),
                validation="PASS",
                approval_ref=("HR-C1" if stage == "EXECUTE_COMPENSATION"
                              else ""))
            prev_out = out
        return cycle

    # ---- registry happy path -------------------------------------------

    def test_record_binds_signed_compensation_receipt(self):
        rec = self._executed()
        registry = self._registry()
        comp = registry.record(
            cycle_id="comp-1", target_receipt_hash=rec.receipt_hash,
            reversible=True, actor_id="compensator",
            input_digest="in-d", output_digest="out-d",
            code_version="v0.5-p88", approval_ref="HR-C1")
        self.assertEqual(comp.target_receipt_hash, rec.receipt_hash)
        self.assertEqual(comp.reversible, "YES")
        self.assertEqual(comp.sequence, 1)
        self.assertEqual(comp.validation, "PASS")
        self.assertTrue(comp.signature and comp.signature_alg)
        self.assertTrue(registry.is_compensated(rec.receipt_hash))
        v = registry.verify_chain()
        self.assertTrue(v["chain_valid"])
        self.assertTrue(v["signatures_valid"])
        self.assertIsNone(v["bad_link"])
        self.assertEqual(v["link_count"], 1)

    # ---- fail-closed target validation ---------------------------------

    def test_unknown_target_refused(self):
        self._executed()
        registry = self._registry()
        with self.assertRaises(CompensationError) as ctx:
            registry.record(
                cycle_id="comp-1",
                target_receipt_hash="f" * 64,
                reversible=True, actor_id="compensator",
                input_digest="i", output_digest="o")
        self.assertEqual(str(ctx.exception), "UNKNOWN_TARGET")

    def test_blocked_by_gate_is_not_compensable(self):
        rec = self._proxy().execute(**_kw("gp-denied",
                                          scope="somewhere-else"))
        self.assertEqual(rec.status, "BLOCKED_BY_GATE")
        registry = self._registry()
        with self.assertRaises(CompensationError) as ctx:
            registry.record(
                cycle_id="comp-1", target_receipt_hash=rec.receipt_hash,
                reversible=True, actor_id="compensator",
                input_digest="i", output_digest="o")
        self.assertEqual(str(ctx.exception),
                         "NOTHING_TO_REVERSE:BLOCKED_BY_GATE")
        self.assertFalse(registry.is_compensated(rec.receipt_hash))

    def test_execution_failed_is_not_compensable(self):
        if self.proxy is not None:
            self.proxy.close()
        for suffix in ("", "-wal", "-shm"):
            p = self.db + suffix
            if os.path.exists(p):
                os.unlink(p)
        rec = self._proxy(_failing_configure).execute(**_kw("gp-bad"))
        self.assertEqual(rec.status, "EXECUTION_FAILED")
        registry = self._registry()
        with self.assertRaises(CompensationError) as ctx:
            registry.record(
                cycle_id="comp-1", target_receipt_hash=rec.receipt_hash,
                reversible=True, actor_id="compensator",
                input_digest="i", output_digest="o")
        self.assertEqual(str(ctx.exception),
                         "NOTHING_TO_REVERSE:EXECUTION_FAILED")

    def test_double_compensation_refused(self):
        rec = self._executed()
        registry = self._registry()
        registry.record(
            cycle_id="comp-1", target_receipt_hash=rec.receipt_hash,
            reversible=True, actor_id="compensator",
            input_digest="i", output_digest="o")
        with self.assertRaises(CompensationError) as ctx:
            registry.record(
                cycle_id="comp-2", target_receipt_hash=rec.receipt_hash,
                reversible=True, actor_id="compensator",
                input_digest="i", output_digest="o")
        self.assertEqual(str(ctx.exception),
                         "COMPENSATION_ALREADY_APPLIED")
        self.assertEqual(registry.verify_chain()["link_count"], 1)

    # ---- verify_chain tamper detection ---------------------------------

    def test_verify_chain_detects_wrong_signer(self):
        rec = self._executed()
        registry = self._registry()
        registry.record(
            cycle_id="comp-1", target_receipt_hash=rec.receipt_hash,
            reversible=True, actor_id="compensator",
            input_digest="i", output_digest="o")
        v = registry.verify_chain(signer=ReceiptSigner(b"x" * 32))
        self.assertTrue(v["chain_valid"])
        self.assertFalse(v["signatures_valid"])
        self.assertEqual(v["bad_link"], 1)

    def test_verify_chain_detects_tampered_receipt_json(self):
        rec = self._executed()
        registry = self._registry()
        registry.record(
            cycle_id="comp-1", target_receipt_hash=rec.receipt_hash,
            reversible=True, actor_id="compensator",
            input_digest="i", output_digest="o")
        conn = sqlite3.connect(self.db)
        conn.execute(
            "UPDATE compensation_links SET receipt_json = "
            "replace(receipt_json, '\"validation\":\"PASS\"', "
            "'\"validation\":\"FORGED\"')")
        conn.commit()
        conn.close()
        v = registry.verify_chain()
        self.assertFalse(v["chain_valid"])
        self.assertFalse(v["signatures_valid"])
        self.assertEqual(v["bad_link"], 1)

    # ---- full cycle with registry integration --------------------------

    def test_full_compensation_cycle_completes(self):
        rec = self._executed()
        executed = {"receipt_hash": rec.receipt_hash,
                    "execution_id": rec.execution_id}
        registry = self._registry()
        cycle = self._run_compensation_cycle(registry, rec.receipt_hash,
                                             executed)
        st = cycle.status()
        self.assertTrue(st["completed"])
        self.assertFalse(st["halted"])
        self.assertEqual(st["stage"], "AUDIT")
        self.assertEqual(st["transition_count"], 7)
        self.assertTrue(registry.is_compensated(rec.receipt_hash))
        v = registry.verify_chain()
        self.assertTrue(v["chain_valid"] and v["signatures_valid"])
        sv = verify_compensation_snapshot(cycle.snapshot(), self.signer)
        self.assertTrue(sv["chain_valid"])
        self.assertTrue(sv["signatures_valid"])
        self.assertEqual(sv["transition_count"], 7)

    def test_compensation_snapshot_tamper_detected(self):
        rec = self._executed()
        registry = self._registry()
        cycle = self._run_compensation_cycle(registry, rec.receipt_hash,
                                             {"receipt_hash":
                                              rec.receipt_hash,
                                              "execution_id":
                                              rec.execution_id})
        snap = cycle.snapshot()
        snap["receipts"][0]["actor_id"] = "FORGED-ACTOR"
        sv = verify_compensation_snapshot(snap, self.signer)
        self.assertFalse(sv["chain_valid"])

    # ---- halt paths -----------------------------------------------------

    def test_approval_denied_halts_before_execute(self):
        rec = self._executed()
        registry = self._registry()
        with self.assertRaises(CompensationError) as ctx:
            self._run_compensation_cycle(
                registry, rec.receipt_hash,
                {"receipt_hash": rec.receipt_hash},
                approval_gate=_approve_no)
        self.assertEqual(str(ctx.exception), "APPROVAL_DENIED")
        self.assertFalse(registry.is_compensated(rec.receipt_hash))

    def test_ensure_approved_denial_records_nothing(self):
        rec = self._executed()
        registry = self._registry()
        cycle = CompensationCycle(
            cycle_id="comp-cycle-5", signer=self.signer,
            approval_gate=_approve_no)
        cycle.transition(actor_id="observer", input_digest="i",
                         output_digest="o", validation="PASS")
        cycle.transition(actor_id="planner", input_digest="i",
                         output_digest="o", validation="PASS")
        cycle.transition(actor_id="planner", input_digest="i",
                         output_digest="o", validation="PASS")
        with self.assertRaises(CompensationError) as ctx:
            cycle.ensure_approved(actor_id="compensator",
                                  approval_ref="HR-C3")
        self.assertEqual(str(ctx.exception), "APPROVAL_DENIED")
        self.assertFalse(registry.is_compensated(rec.receipt_hash))
        self.assertTrue(cycle.status()["halted"])
        self.assertEqual(cycle.status()["transition_count"], 4)
        last = cycle.snapshot()["receipts"][-1]
        self.assertEqual(last["validation"], "FAIL:APPROVAL_DENIED")
        sv = verify_compensation_snapshot(cycle.snapshot(), self.signer)
        self.assertTrue(sv["chain_valid"])

    def test_ensure_approved_then_transition_asks_once(self):
        rec = self._executed()
        registry = self._registry()
        prompts = []

        def gate(req):
            prompts.append(req)
            return "APPROVED"

        cycle = CompensationCycle(
            cycle_id="comp-cycle-6", signer=self.signer,
            approval_gate=gate)
        cycle.transition(actor_id="observer", input_digest="i",
                         output_digest="o", validation="PASS")
        cycle.transition(actor_id="planner", input_digest="i",
                         output_digest="o", validation="PASS")
        cycle.transition(actor_id="planner", input_digest="i",
                         output_digest="o", validation="PASS")
        cycle.ensure_approved(actor_id="compensator", approval_ref="HR-C4")
        # handler would run here (registry.record) — simulate minimal:
        comp = registry.record(
            cycle_id="comp-cycle-6",
            target_receipt_hash=rec.receipt_hash,
            reversible=True, actor_id="compensator",
            input_digest="i", output_digest="o",
            approval_ref="HR-C4")
        cycle.transition(actor_id="compensator",
                         input_digest=comp.receipt_hash,
                         output_digest="o", validation="PASS",
                         approval_ref="HR-C4")
        self.assertEqual(len(prompts), 1)  # asked EXACTLY once
        self.assertEqual(cycle.status()["stage"],
                         "EXECUTE_COMPENSATION")

    def test_missing_approval_ref_halts(self):
        rec = self._executed()
        registry = self._registry()
        cycle = CompensationCycle(
            cycle_id="comp-cycle-2", signer=self.signer,
            approval_gate=_approve_yes)
        cycle.transition(actor_id="observer",
                         input_digest="i", output_digest="o",
                         validation="PASS")
        cycle.transition(actor_id="planner",
                         input_digest="i", output_digest="o",
                         validation="PASS")
        cycle.transition(actor_id="planner",
                         input_digest="i", output_digest="o",
                         validation="PASS")
        with self.assertRaises(CompensationError) as ctx:
            cycle.transition(actor_id="compensator",
                             input_digest="i", output_digest="o",
                             validation="PASS", approval_ref="")
        self.assertEqual(str(ctx.exception), "APPROVAL_REQUIRED")
        self.assertTrue(cycle.status()["halted"])
        self.assertEqual(cycle.status()["transition_count"], 4)
        with self.assertRaises(CompensationError):
            cycle.transition(actor_id="x", input_digest="i",
                             output_digest="o", validation="PASS")

    def test_self_attestation_blocked(self):
        rec = self._executed()
        registry = self._registry()
        cycle = CompensationCycle(
            cycle_id="comp-cycle-3", signer=self.signer,
            approval_gate=_approve_yes)
        cycle.transition(actor_id="planner", input_digest="i",
                         output_digest="o", validation="PASS")
        cycle.transition(actor_id="planner", input_digest="i",
                         output_digest="o", validation="PASS")
        cycle.transition(actor_id="planner", input_digest="i",
                         output_digest="o", validation="PASS")
        cycle.transition(actor_id="compensator", input_digest="i",
                         output_digest="o", validation="PASS",
                         approval_ref="HR-C2")
        cycle.transition(actor_id="verifier", input_digest="i",
                         output_digest="o", validation="PASS")
        with self.assertRaises(CompensationError) as ctx:
            # transition ENTERING ATTEST: actor must not be a producer
            cycle.transition(actor_id="compensator", input_digest="i",
                             output_digest="o", validation="PASS")
        self.assertEqual(str(ctx.exception), "SELF_ATTESTATION_BLOCKED")
        self.assertTrue(cycle.status()["halted"])
        # the halt itself is recorded as a signed FAIL receipt
        last = cycle.snapshot()["receipts"][-1]
        self.assertTrue(last["validation"].startswith("FAIL:"))
        self.assertTrue(last["signature"])
        sv = verify_compensation_snapshot(cycle.snapshot(), self.signer)
        self.assertTrue(sv["chain_valid"])

    def test_validation_failure_halts_with_signed_fail(self):
        rec = self._executed()
        self._registry()
        cycle = CompensationCycle(cycle_id="comp-cycle-4",
                                  signer=self.signer)
        with self.assertRaises(CompensationError) as ctx:
            cycle.transition(actor_id="observer", input_digest="i",
                             output_digest="o", validation="DRIFT")
        self.assertEqual(str(ctx.exception),
                         "VALIDATION_FAILED_AT:START")
        snap = cycle.snapshot()
        self.assertTrue(snap["halted"])
        self.assertEqual(len(snap["receipts"]), 1)
        last = snap["receipts"][0]
        self.assertEqual(last["to_stage"], "IDENTIFY")
        self.assertEqual(last["validation"], "DRIFT")
        sv = verify_compensation_snapshot(snap, self.signer)
        self.assertTrue(sv["chain_valid"])
        self.assertTrue(sv["signatures_valid"])

    # ---- constructor validation -----------------------------------------

    def test_constructor_validation(self):
        with self.assertRaises(ValueError):
            CompensationCycle(cycle_id="", signer=self.signer)
        with self.assertRaises(ValueError):
            CompensationCycle(cycle_id="c", signer="not-a-signer")
        with self.assertRaises(ValueError):
            CompensationCycle(cycle_id="c", signer=self.signer,
                              approval_gate="not-callable")
        with self.assertRaises(ValueError):
            CompensationRegistry("", self.signer)
        with self.assertRaises(ValueError):
            CompensationRegistry(self.db, "not-a-signer")


if __name__ == "__main__":
    unittest.main()
