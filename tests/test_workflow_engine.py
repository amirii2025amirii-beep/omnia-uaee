import unittest

from omnia_dev_engine.trust_core_v1.plan_schema import PlanProposal, PlanStep
from omnia_dev_engine.trust_core_v1.workflow_engine import GovernedWorkflowEngine


def _plan(steps):
    return PlanProposal(plan_id="wf-1", goal="demo", steps=tuple(steps))


S1 = PlanStep("s1", "first", "SIMULATED")
S2 = PlanStep("s2", "second", "SIMULATED", depends_on=("s1",))
S3 = PlanStep("s3", "third", "SIMULATED", depends_on=("s2",))


class Recorder:
    def __init__(self, script=None):
        self.script = list(script or [])
        self.calls = []
        self.rolls = []

    def run(self, step):
        self.calls.append(step.step_id)
        if self.script:
            return self.script.pop(0)
        return {"status": "EXECUTED", "error_note": ""}

    def roll(self, step):
        self.rolls.append(step.step_id)
        return {"status": "EXECUTED", "error_note": ""}


FAIL_S1 = {"status": "EXECUTION_FAILED", "error_note": "X"}
FAIL_S2 = {"status": "EXECUTION_FAILED", "error_note": "EXECUTION_ERROR:Boom"}
OK = {"status": "EXECUTED", "error_note": ""}


class TestGovernedWorkflowEngine(unittest.TestCase):
    def test_all_steps_executed_no_rollback(self):
        rec = Recorder()
        eng = GovernedWorkflowEngine(rec.run, rec.roll, reversible_steps=("s1", "s2", "s3"))
        res = eng.execute(_plan([S1, S2, S3]))
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(res["executed"], ["s1", "s2", "s3"])
        self.assertEqual(res["rolled_back"], [])
        self.assertEqual(res["recovery_status"], "NONE")
        self.assertEqual(rec.rolls, [])

    def test_failure_mid_plan_rolls_back_reversible_in_reverse(self):
        rec = Recorder(script=[dict(OK), dict(FAIL_S2)])
        eng = GovernedWorkflowEngine(rec.run, rec.roll, reversible_steps=("s1", "s2", "s3"))
        res = eng.execute(_plan([S1, S2, S3]))
        self.assertEqual(res["failed_step"], "s2")
        self.assertEqual(res["skipped"], ["s3"])
        self.assertEqual(res["rolled_back"], ["s1"])
        self.assertEqual(res["rollback_failed"], [])
        self.assertEqual(res["recovery_status"], "FULL")
        self.assertEqual(res["status"], "ROLLED_BACK")
        self.assertEqual(rec.rolls, ["s1"])

    def test_rollback_order_is_reverse_of_execution(self):
        rec = Recorder(script=[dict(OK), dict(OK), dict(OK), dict(FAIL_S2)])
        plan = _plan([
            PlanStep("a", "a", "SIMULATED"),
            PlanStep("b", "b", "SIMULATED", depends_on=("a",)),
            PlanStep("c", "c", "SIMULATED", depends_on=("a",)),
            PlanStep("d", "d", "SIMULATED", depends_on=("b", "c")),
        ])
        eng = GovernedWorkflowEngine(rec.run, rec.roll,
                                     reversible_steps=("a", "b", "c", "d"))
        res = eng.execute(plan)
        self.assertEqual(res["status"], "ROLLED_BACK")
        self.assertEqual(rec.rolls, list(reversed(res["executed"])))

    def test_non_reversible_steps_not_rolled_back(self):
        rec = Recorder(script=[dict(OK), dict(FAIL_S2)])
        eng = GovernedWorkflowEngine(rec.run, rec.roll, reversible_steps=())
        res = eng.execute(_plan([S1, S2, S3]))
        self.assertEqual(res["status"], "PARTIAL")
        self.assertEqual(res["rolled_back"], [])
        self.assertEqual(res["recovery_status"], "NONE")
        self.assertEqual(rec.rolls, [])

    def test_rollback_failure_gives_partial(self):
        rec = Recorder(script=[dict(OK), dict(FAIL_S2)])
        eng = GovernedWorkflowEngine(rec.run, rec.roll, reversible_steps=("s1",))
        orig_roll = rec.roll

        def roll(step):
            if step.step_id == "s1":
                return {"status": "ROLLBACK_FAILED", "error_note": "UNDO_REJECTED"}
            return orig_roll(step)

        eng._rollback_step = roll
        res = eng.execute(_plan([S1, S2, S3]))
        self.assertEqual(res["rolled_back"], [])
        self.assertEqual(res["rollback_failed"],
                         [{"step_id": "s1", "error_note": "UNDO_REJECTED"}])
        self.assertEqual(res["recovery_status"], "PARTIAL")
        self.assertEqual(res["status"], "PARTIAL")

    def test_no_steps_executed_recovery_none(self):
        rec = Recorder(script=[dict(FAIL_S1)])
        eng = GovernedWorkflowEngine(rec.run, rec.roll, reversible_steps=("s1",))
        res = eng.execute(_plan([S1, S2]))
        self.assertEqual(res["failed_step"], "s1")
        self.assertEqual(res["executed"], [])
        self.assertEqual(res["rolled_back"], [])
        self.assertEqual(res["recovery_status"], "NONE")
        self.assertEqual(res["status"], "PARTIAL")
        self.assertEqual(rec.rolls, [])

    def test_rollback_exception_fail_closed(self):
        rec = Recorder(script=[dict(OK), dict(FAIL_S2)])

        def roll(step):
            raise RuntimeError("undo crashed")

        eng = GovernedWorkflowEngine(rec.run, roll, reversible_steps=("s1",))
        res = eng.execute(_plan([S1, S2, S3]))
        self.assertEqual(res["rolled_back"], [])
        self.assertEqual(res["rollback_failed"][0]["step_id"], "s1")
        self.assertIn("ROLLBACK_ERROR:RuntimeError",
                      res["rollback_failed"][0]["error_note"])
        self.assertEqual(res["status"], "PARTIAL")

    def test_rollback_non_dict_result_fail_closed(self):
        rec = Recorder(script=[dict(OK), dict(FAIL_S2)])

        def roll(step):
            return "not-a-dict"

        eng = GovernedWorkflowEngine(rec.run, roll, reversible_steps=("s1",))
        res = eng.execute(_plan([S1, S2]))
        self.assertEqual(res["rollback_failed"][0]["error_note"], "BAD_ROLLBACK_RESULT")
        self.assertEqual(res["status"], "PARTIAL")

    def test_reversible_step_not_in_plan_raises(self):
        rec = Recorder()
        eng = GovernedWorkflowEngine(rec.run, rec.roll, reversible_steps=("ghost",))
        with self.assertRaises(ValueError):
            eng.execute(_plan([S1, S2]))

    def test_invalid_constructor(self):
        rec = Recorder()
        with self.assertRaises(ValueError):
            GovernedWorkflowEngine("nope", rec.roll)
        with self.assertRaises(ValueError):
            GovernedWorkflowEngine(rec.run, "nope")
        with self.assertRaises(ValueError):
            GovernedWorkflowEngine(rec.run, rec.roll, max_steps=0)

    def test_plan_invalid_never_touches_run_step(self):
        rec = Recorder()
        eng = GovernedWorkflowEngine(rec.run, rec.roll, reversible_steps=("s1",))
        bad = _plan([PlanStep("s1", "d", "LOCAL_CMD")])
        res = eng.execute(bad)
        self.assertEqual(res["status"], "PLAN_INVALID")
        self.assertEqual(rec.calls, [])
        self.assertEqual(rec.rolls, [])

    def test_skip_rest_after_halt_even_with_reverse_deps(self):
        rec = Recorder(script=[dict(OK), dict(FAIL_S2)])
        eng = GovernedWorkflowEngine(rec.run, rec.roll, reversible_steps=("s1", "s3"))
        res = eng.execute(_plan([S1, S2, S3]))
        self.assertEqual(res["skipped"], ["s3"])
        self.assertNotIn("s3", res["step_results"])
        self.assertEqual(rec.calls, ["s1", "s2"])


if __name__ == "__main__":
    unittest.main()
