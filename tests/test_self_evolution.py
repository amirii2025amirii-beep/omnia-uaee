import json
import unittest

from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner
from omnia_dev_engine.trust_core_v1.self_evolution import (
    STAGES,
    SelfEvolutionCycle,
    SelfEvolutionError,
    verify_snapshot,
)


def _approve_yes(_req):
    return "APPROVED"


def _approve_no(_req):
    return "DENIED"


def _adv(cycle, actor, i, **kw):
    return cycle.transition(
        actor_id=actor, input_digest=f"in-{i}", output_digest=f"out-{i}",
        validation="PASS", **kw)


class TestSelfEvolutionCycle(unittest.TestCase):
    def setUp(self):
        self.signer = ReceiptSigner(b"s" * 32)

    def _happy(self, approval=_approve_yes):
        c = SelfEvolutionCycle(cycle_id="cyc-1", signer=self.signer,
                               code_version="v0.5-test", approval_gate=approval)
        _adv(c, "discoverer", 1)
        _adv(c, "proposer", 2)
        _adv(c, "planner", 3)
        _adv(c, "executor", 4, approval_ref="HR-77")
        _adv(c, "evaluator", 5)
        _adv(c, "attestator", 6)
        _adv(c, "auditor", 7)
        return c

    def test_full_cycle_completed_chain_valid(self):
        c = self._happy()
        self.assertEqual(c.current_stage, "POST_DEPLOYMENT_AUDIT")
        st = c.status()
        self.assertTrue(st["completed"])
        self.assertFalse(st["halted"])
        self.assertEqual(st["transition_count"], 7)
        v = c.verify_chain()
        self.assertTrue(v["chain_valid"])
        self.assertTrue(v["signatures_valid"])

    def test_receipt_binds_required_fields(self):
        c = SelfEvolutionCycle(cycle_id="cyc-2", signer=self.signer)
        rec = _adv(c, "discoverer", 1)
        self.assertEqual(rec.from_stage, "START")
        self.assertEqual(rec.to_stage, "DISCOVER")
        self.assertEqual(rec.actor_id, "discoverer")
        self.assertEqual(rec.code_version, "unset")
        self.assertEqual(rec.input_digest, "in-1")
        self.assertEqual(rec.output_digest, "out-1")
        self.assertEqual(rec.validation, "PASS")
        self.assertEqual(rec.sequence, 1)
        self.assertTrue(rec.signature)
        rec2 = _adv(c, "proposer", 2)
        self.assertEqual(rec2.prev_transition_hash, rec.transition_hash)

    def test_human_approval_recorded_in_receipt(self):
        c = SelfEvolutionCycle(cycle_id="cyc-3", signer=self.signer,
                               approval_gate=_approve_yes)
        for i in range(3):
            _adv(c, "actor", i)
        rec = c.transition(actor_id="executor", input_digest="in-x",
                           output_digest="out-x", validation="PASS",
                           approval_ref="HR-42")
        self.assertEqual(rec.to_stage, "EXECUTE")
        self.assertEqual(rec.approval_ref, "HR-42")
        self.assertEqual(c.snapshot()["receipts"][0]["approval_ref"], "")

    def test_approval_denied_halts_cycle(self):
        c = SelfEvolutionCycle(cycle_id="cyc-4", signer=self.signer,
                               approval_gate=_approve_no)
        for i in range(3):
            _adv(c, "actor", i)
        with self.assertRaises(SelfEvolutionError) as ctx:
            _adv(c, "executor", 4, approval_ref="HR-77")
        self.assertIn("APPROVAL_DENIED", str(ctx.exception))
        self.assertTrue(c.status()["halted"])
        with self.assertRaises(SelfEvolutionError):
            _adv(c, "evaluator", 5)

    def test_approval_missing_ref_halts(self):
        c = SelfEvolutionCycle(cycle_id="cyc-5", signer=self.signer,
                               approval_gate=_approve_yes)
        for i in range(3):
            _adv(c, "actor", i)
        with self.assertRaises(SelfEvolutionError):
            _adv(c, "executor", 4)
        self.assertEqual(c.status()["halt_reason"], "APPROVAL_REQUIRED")

    def test_no_callback_means_denied(self):
        c = SelfEvolutionCycle(cycle_id="cyc-6", signer=self.signer)
        for i in range(3):
            _adv(c, "actor", i)
        with self.assertRaises(SelfEvolutionError):
            _adv(c, "executor", 4, approval_ref="HR-99")
        self.assertEqual(c.status()["halt_reason"], "APPROVAL_DENIED")

    def test_validation_failure_halts_at_stage(self):
        c = SelfEvolutionCycle(cycle_id="cyc-7", signer=self.signer)
        _adv(c, "discoverer", 1)
        with self.assertRaises(SelfEvolutionError) as ctx:
            c.transition(actor_id="proposer", input_digest="in-2",
                         output_digest="out-2", validation="FAIL:bad-plan")
        self.assertIn("VALIDATION_FAILED_AT:DISCOVER", str(ctx.exception))
        self.assertTrue(c.status()["halted"])

    def test_self_attestation_blocked(self):
        c = SelfEvolutionCycle(cycle_id="cyc-8", signer=self.signer,
                               approval_gate=_approve_yes)
        _adv(c, "discoverer", 1)
        _adv(c, "proposer", 2)
        _adv(c, "planner", 3)
        _adv(c, "executor", 4, approval_ref="HR-1")
        _adv(c, "evaluator", 5)
        with self.assertRaises(SelfEvolutionError) as ctx:
            _adv(c, "proposer", 6)  # same actor as PROPOSE -> must halt
        self.assertIn("SELF_ATTESTATION_BLOCKED", str(ctx.exception))

    def test_completion_then_transition_halts(self):
        c = self._happy()
        with self.assertRaises(SelfEvolutionError) as ctx:
            _adv(c, "auditor", 8)
        self.assertIn("NO_NEXT_STAGE", str(ctx.exception))

    def test_wrong_key_fails_signatures_chain_intact(self):
        c = self._happy()
        other = ReceiptSigner(b"other".ljust(32, b"-"))
        v = c.verify_chain(other)
        self.assertTrue(v["chain_valid"])
        self.assertFalse(v["signatures_valid"])

    def test_snapshot_roundtrip_and_tamper_detected(self):
        c = self._happy()
        snap = json.loads(json.dumps(c.snapshot()))
        v = verify_snapshot(snap, self.signer)
        self.assertTrue(v["chain_valid"])
        self.assertTrue(v["signatures_valid"])
        snap["receipts"][3]["approval_ref"] = "FORGED-1"
        v2 = verify_snapshot(snap, self.signer)
        self.assertFalse(v2["chain_valid"])

    def test_constructor_errors(self):
        with self.assertRaises(ValueError):
            SelfEvolutionCycle(cycle_id="", signer=self.signer)
        with self.assertRaises(ValueError):
            SelfEvolutionCycle(cycle_id="c", signer="not-a-signer")
        with self.assertRaises(ValueError):
            SelfEvolutionCycle(cycle_id="c", signer=self.signer,
                               approval_gate="not-callable")
        c = SelfEvolutionCycle(cycle_id="c", signer=self.signer)
        with self.assertRaises(ValueError):
            c.transition(actor_id="", input_digest="i", output_digest="o",
                         validation="PASS")
        with self.assertRaises(ValueError):
            c.transition(actor_id="a", input_digest="  ", output_digest="o",
                         validation="PASS")


if __name__ == "__main__":
    unittest.main()
