import unittest

from omnia_dev_engine.trust_core_v1.plan_schema import (
    MAX_PLAN_STEPS,
    PlanProposal,
    PlanStep,
    PlanValidator,
)


def _plan(*steps: PlanStep, plan_id: str = "plan-1", goal: str = "g") -> PlanProposal:
    return PlanProposal(plan_id=plan_id, goal=goal, steps=tuple(steps))


class TestPlanSchema(unittest.TestCase):
    def test_valid_chain_plan(self):
        p = _plan(
            PlanStep("s1", "fetch evidence", "SIMULATED"),
            PlanStep("s2", "call model", "HTTP", ("s1",)),
            PlanStep("s3", "store result", "MEMORY", ("s2",)),
        )
        rep = PlanValidator(p).report()
        self.assertTrue(rep["valid"])
        self.assertEqual(rep["cycles"], [])
        self.assertEqual(rep["roots"], ["s1"])
        self.assertEqual(rep["order"], ["s1", "s2", "s3"])

    def test_cycle_invalidates_plan(self):
        p = _plan(
            PlanStep("s1", "a", "SIMULATED", ("s2",)),
            PlanStep("s2", "b", "SIMULATED", ("s1",)),
        )
        rep = PlanValidator(p).report()
        self.assertFalse(rep["valid"])
        self.assertEqual(rep["cycles"], [["s1", "s2"]])
        self.assertEqual(rep["order"], [])

    def test_dangling_dependency_detected(self):
        p = _plan(PlanStep("s1", "a", "SIMULATED", ("ghost",)))
        rep = PlanValidator(p).report()
        self.assertFalse(rep["valid"])
        self.assertEqual(rep["dangling"], [{"step_id": "s1", "missing": ["ghost"]}])

    def test_bad_executor_kind_detected(self):
        p = _plan(PlanStep("s1", "rm -rf", "SHELL"))
        rep = PlanValidator(p).report()
        self.assertFalse(rep["valid"])
        self.assertEqual(rep["bad_kinds"], [{"step_id": "s1", "kind": "SHELL"}])

    def test_duplicate_step_ids_detected(self):
        p = _plan(
            PlanStep("s1", "a", "SIMULATED"),
            PlanStep("s1", "b", "SIMULATED"),
        )
        rep = PlanValidator(p).report()
        self.assertFalse(rep["valid"])
        self.assertEqual(rep["duplicates"], ["s1"])

    def test_over_step_budget_detected(self):
        p = _plan(*[PlanStep(f"s{i}", "x", "SIMULATED") for i in range(3)])
        rep = PlanValidator(p, max_steps=2).report()
        self.assertFalse(rep["valid"])
        self.assertTrue(rep["over_limit"])
        self.assertEqual(rep["max_steps"], 2)

    def test_empty_fields_detected(self):
        p = _plan(PlanStep("s1", "", "SIMULATED"))
        rep = PlanValidator(p).report()
        self.assertFalse(rep["valid"])
        self.assertEqual(rep["empty_fields"], ["s1"])

    def test_empty_plan_invalid(self):
        rep = PlanValidator(_plan()).report()
        self.assertFalse(rep["valid"])
        self.assertEqual(rep["steps"], 0)

    def test_payload_roundtrip(self):
        p = _plan(
            PlanStep("s1", "fetch", "SIMULATED"),
            PlanStep("s2", "use", "HTTP", ("s1",)),
        )
        clone = PlanProposal.from_payload(p.payload())
        self.assertEqual(clone, p)

    def test_from_payload_rejects_non_dict(self):
        with self.assertRaises(ValueError):
            PlanProposal.from_payload("nope")

    def test_execution_order_diamond(self):
        p = _plan(
            PlanStep("s1", "root", "SIMULATED"),
            PlanStep("s2", "left", "SIMULATED", ("s1",)),
            PlanStep("s3", "right", "SIMULATED", ("s1",)),
            PlanStep("s4", "join", "MEMORY", ("s2", "s3")),
        )
        order = PlanValidator(p).execution_order()
        self.assertEqual(order[0], "s1")
        self.assertEqual(order[-1], "s4")
        self.assertEqual(len(order), 4)


if __name__ == "__main__":
    unittest.main()
