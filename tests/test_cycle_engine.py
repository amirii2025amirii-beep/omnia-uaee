import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, "/tmp/omnia")

from omnia_dev_engine.trust_core_v1.cycle_engine import (
    CYCLE_ENGINE_VERSION,
    CycleEngineError,
    GovernedCycleEngine,
)
from omnia_dev_engine.trust_core_v1.frontier_director import (
    ArchitectureResearchLedger,
    ComputeDispatchPlanner,
    ResearchDiscoveryStage,
)
from omnia_dev_engine.trust_core_v1.progress_ledger import ProgressLedger
from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner

DIGEST = "b" * 64

GOOD = ('{"proposals": [{"proposal_id": "rp-1", "title": "T1", '
        '"hypothesis": "H1", "rationale": "R1"}]}')
BAD = "no json here at all"


class _FakeChain:
    """Mimics GovernedProviderFallbackChain.complete() contract."""

    def __init__(self, outputs):
        self._outputs = list(outputs)
        self.calls = []

    def complete(self, *, subject_id, prompt):
        self.calls.append(prompt)
        out = self._outputs.pop(0) if self._outputs else None
        if out is None:
            return {"status": "ALL_PROVIDERS_FAILED", "attempts": []}
        return {"status": "EXECUTED", "provider_id": "prov-test",
                "attempt": 1, "output": out,
                "output_digest": "dg" * 32, "receipt": {},
                "attempts": []}


class _StubPolicy:
    def __init__(self):
        self.rule_id = "rule-e2e"
        self.action_type = "research.dispatch"
        self.verdict = "REVIEW"
        self.requires_human_approval = True


def build(tmp, outputs, max_replans=3):
    signer = ReceiptSigner(b"c" * 32)
    led = ProgressLedger(os.path.join(tmp, "pl.sqlite3"), signer,
                         max_replans_per_cycle=max_replans)
    fled = ArchitectureResearchLedger(
        os.path.join(tmp, "fd.sqlite3"), signer)
    chain = _FakeChain(outputs)
    disc = ResearchDiscoveryStage(chain, fled)
    planner = ComputeDispatchPlanner(
        fled, allowed_kinds=("SIMULATED", "EVALUATION"))
    return GovernedCycleEngine(led, disc, planner), led, fled


class TestEngine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="omnia94-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_version_constant(self):
        self.assertEqual(CYCLE_ENGINE_VERSION, "omnia-cycle-engine-v1")

    def test_run_cycle_open_with_recorded_proposals(self):
        eng, led, _ = build(self.tmp, [GOOD])
        r = eng.run_cycle("cy-1", DIGEST, "obj", "goal")
        self.assertEqual(r["status"], "OPEN")
        self.assertEqual(len(r["recorded"]), 1)
        st = led.cycle_state("cy-1")
        self.assertEqual(st["status"], "OPEN")
        self.assertEqual(st["steps"], 1)
        self.assertEqual(st["task_digest"], DIGEST)

    def test_stalled_discovery_leaves_cycle_open(self):
        eng, led, _ = build(self.tmp, [])
        r = eng.run_cycle("cy-1", DIGEST, "obj", "goal")
        self.assertEqual(r["status"], "STALLED")
        self.assertEqual(led.cycle_state("cy-1")["status"], "OPEN")

    def test_replan_uses_ledger_budget(self):
        eng, led, _ = build(self.tmp, [GOOD], max_replans=2)
        eng.run_cycle("cy-1", DIGEST, "obj", "goal")
        eng.replan("cy-1", "r1")
        eng.replan("cy-1", "r2")
        with self.assertRaises(Exception) as ctx:
            eng.replan("cy-1", "r3")
        self.assertEqual(str(ctx.exception), "REPLAN_BUDGET_EXHAUSTED")
        self.assertEqual(led.cycle_state("cy-1")["replans"], 2)

    def test_attach_plan_refuses_cold_proposal(self):
        eng, led, _ = build(self.tmp, [GOOD])
        eng.run_cycle("cy-1", DIGEST, "obj", "goal")
        with self.assertRaises(Exception) as ctx:
            eng.attach_plan("cy-1", "rp-1")
        self.assertEqual(str(ctx.exception), "NOT_SUBSTANTIATED")
        # nothing was recorded: the refusal left no step behind
        self.assertEqual(led.cycle_state("cy-1")["steps"], 1)

    def test_attach_plan_requires_open_cycle(self):
        eng, led, _ = build(self.tmp, [GOOD])
        eng.run_cycle("cy-1", DIGEST, "obj", "goal")
        eng.close("cy-1", "closed by human")
        with self.assertRaises(CycleEngineError) as ctx:
            eng.attach_plan("cy-1", "rp-1", policy=_StubPolicy())
        self.assertEqual(str(ctx.exception), "CYCLE_NOT_OPEN")

    def test_close_then_state_closed(self):
        eng, led, _ = build(self.tmp, [GOOD])
        eng.run_cycle("cy-1", DIGEST, "obj", "goal")
        eng.close("cy-1", "done by governance")
        self.assertEqual(led.cycle_state("cy-1")["status"], "CLOSED")

    def test_constructor_validation(self):
        signer = ReceiptSigner(b"d" * 32)
        led = ProgressLedger(os.path.join(self.tmp, "a.db"), signer)
        with self.assertRaises(ValueError):
            GovernedCycleEngine("not-a-ledger", None, None)
        self.assertTrue(isinstance(led, ProgressLedger))


class TestEndToEnd(unittest.TestCase):
    def test_full_governed_cycle(self):
        tmp = tempfile.mkdtemp(prefix="omnia94e2e-")
        try:
            eng, led, fled = build(tmp, [GOOD])
            r = eng.run_cycle("cy-9", DIGEST, "improve orchestration",
                              "governed orchestration")
            self.assertEqual(r["status"], "OPEN")
            # the model can never promote: proposal is still cold here
            self.assertEqual(
                fled.latest_verdict("rp-1")["verdict"],
                "UNSUBSTANTIATED")
            with self.assertRaises(Exception):
                eng.attach_plan("cy-9", "rp-1")
            # a human promotes with real evidence receipts
            fled.update_verdict("rp-1", "SUBSTANTIATED",
                                evidence_receipt_refs=["receipt-1"])
            # ungated non-simulated kinds are still refused
            with self.assertRaises(Exception):
                eng.attach_plan("cy-9", "rp-1")
            # with the REVIEW + human-approval policy, the plan attaches
            plan = eng.attach_plan("cy-9", "rp-1", policy=_StubPolicy())
            self.assertEqual(
                [s["executor_kind"] for s in plan["steps"]],
                ["SIMULATED", "EVALUATION"])
            self.assertTrue(led.verify_chain()["valid"])
            st = led.cycle_state("cy-9")
            self.assertEqual(st["steps"], 2)
            eng.close("cy-9", "plan attached, awaiting execution")
            self.assertEqual(led.stats()["cycles_closed"], 1)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
