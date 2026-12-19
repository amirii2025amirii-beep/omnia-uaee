import unittest

from omnia_dev_engine.trust_core_v1.plan_executor import PlanExecutor
from omnia_dev_engine.trust_core_v1.plan_schema import PlanProposal, PlanStep


def _plan(*steps, plan_id="plan-1", goal="g"):
    return PlanProposal(plan_id=plan_id, goal=goal, steps=tuple(steps))


def _runner(outcomes):
    calls = []

    def run_step(step):
        calls.append(step.step_id)
        r = outcomes[step.step_id]
        if isinstance(r, Exception):
            raise r
        return r

    run_step.calls = calls
    return run_step


OK = {"status": "EXECUTED", "output_digest": "d"}


class TestPlanExecutor(unittest.TestCase):
    def test_happy_path_chain(self):
        run = _runner({"s1": OK, "s2": OK, "s3": OK})
        p = _plan(
            PlanStep("s1", "fetch", "SIMULATED"),
            PlanStep("s2", "call", "HTTP", ("s1",)),
            PlanStep("s3", "store", "SIMULATED", ("s2",)),
        )
        res = PlanExecutor(run).execute(p)
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(res["executed"], ["s1", "s2", "s3"])
        self.assertEqual(res["failed_step"], "")
        self.assertEqual(res["skipped"], [])
        self.assertEqual(run.calls, ["s1", "s2", "s3"])

    def test_diamond_dependency_order(self):
        run = _runner({k: OK for k in ("s1", "s2", "s3", "s4")})
        p = _plan(
            PlanStep("s1", "root", "SIMULATED"),
            PlanStep("s2", "left", "SIMULATED", ("s1",)),
            PlanStep("s3", "right", "SIMULATED", ("s1",)),
            PlanStep("s4", "join", "SIMULATED", ("s2", "s3")),
        )
        res = PlanExecutor(run).execute(p)
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(run.calls[0], "s1")
        self.assertEqual(run.calls[-1], "s4")
        self.assertEqual(len(run.calls), 4)

    def test_fail_closed_on_middle_step(self):
        run = _runner({"s1": OK, "s2": {"status": "BLOCKED_BY_GATE"}, "s3": OK})
        p = _plan(
            PlanStep("s1", "a", "SIMULATED"),
            PlanStep("s2", "b", "SIMULATED", ("s1",)),
            PlanStep("s3", "c", "SIMULATED", ("s2",)),
        )
        res = PlanExecutor(run).execute(p)
        self.assertEqual(res["status"], "PARTIAL")
        self.assertEqual(res["executed"], ["s1"])
        self.assertEqual(res["failed_step"], "s2")
        self.assertEqual(res["skipped"], ["s3"])
        self.assertEqual(run.calls, ["s1", "s2"])
        self.assertNotIn("s3", res["step_results"])

    def test_run_step_exception_fails_closed(self):
        run = _runner({"s1": OK, "s2": RuntimeError("boom"), "s3": OK})
        p = _plan(
            PlanStep("s1", "a", "SIMULATED"),
            PlanStep("s2", "b", "SIMULATED", ("s1",)),
            PlanStep("s3", "c", "SIMULATED", ("s2",)),
        )
        res = PlanExecutor(run).execute(p)
        self.assertEqual(res["status"], "PARTIAL")
        self.assertEqual(res["failed_step"], "s2")
        self.assertTrue(res["step_results"]["s2"]["status"].startswith("RUN_STEP_ERROR:"))
        self.assertNotIn("s3", res["step_results"])

    def test_non_dict_result_fails_closed(self):
        run = _runner({"s1": "not a dict"})
        res = PlanExecutor(run).execute(_plan(PlanStep("s1", "a", "SIMULATED")))
        self.assertEqual(res["status"], "PARTIAL")
        self.assertEqual(res["step_results"]["s1"]["status"], "BAD_RESULT_TYPE")

    def test_missing_status_fails_closed(self):
        run = _runner({"s1": {"output": "x"}})
        res = PlanExecutor(run).execute(_plan(PlanStep("s1", "a", "SIMULATED")))
        self.assertEqual(res["status"], "PARTIAL")
        self.assertEqual(res["step_results"]["s1"]["status"], "NO_STATUS")

    def test_invalid_plan_never_runs(self):
        run = _runner({})
        p = _plan(
            PlanStep("s1", "a", "SIMULATED", ("s2",)),
            PlanStep("s2", "b", "SIMULATED", ("s1",)),
        )
        res = PlanExecutor(run).execute(p)
        self.assertEqual(res["status"], "PLAN_INVALID")
        self.assertEqual(run.calls, [])
        self.assertFalse(res["report"]["valid"])

    def test_local_cmd_rejected_by_default(self):
        run = _runner({})
        p = _plan(PlanStep("s1", "rm -rf /", "LOCAL_CMD"))
        res = PlanExecutor(run).execute(p)
        self.assertEqual(res["status"], "PLAN_INVALID")
        self.assertEqual(run.calls, [])
        self.assertTrue(res["report"]["bad_kinds"])

    def test_custom_allowed_kinds_narrow(self):
        run = _runner({})
        p = _plan(PlanStep("s1", "http step", "HTTP"))
        res = PlanExecutor(run, allowed_kinds=("SIMULATED",)).execute(p)
        self.assertEqual(res["status"], "PLAN_INVALID")
        self.assertEqual(run.calls, [])

    def test_empty_plan_invalid(self):
        run = _runner({})
        res = PlanExecutor(run).execute(_plan())
        self.assertEqual(res["status"], "PLAN_INVALID")

    def test_invalid_constructor(self):
        with self.assertRaises(ValueError):
            PlanExecutor("not callable")
        with self.assertRaises(ValueError):
            PlanExecutor(lambda s: OK, max_steps=0)

    def test_result_metadata_present(self):
        run = _runner({"s1": OK})
        res = PlanExecutor(run).execute(_plan(PlanStep("s1", "fetch", "SIMULATED"), goal="my-goal"))
        entry = res["step_results"]["s1"]
        self.assertEqual(entry["step_id"], "s1")
        self.assertEqual(entry["executor_kind"], "SIMULATED")
        self.assertEqual(entry["output_digest"], "d")
        self.assertTrue(res["report"]["valid"])
        self.assertEqual(res["plan_id"], "plan-1")
        self.assertEqual(res["goal"], "my-goal")


if __name__ == "__main__":
    unittest.main()
