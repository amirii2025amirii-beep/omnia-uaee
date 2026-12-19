import threading
import time
import unittest

from omnia_dev_engine.trust_core_v1.parallel_executor import GovernedParallelExecutor
from omnia_dev_engine.trust_core_v1.plan_schema import PlanProposal, PlanStep

SIM_ONLY = ("SIMULATED",)

OK = {"status": "EXECUTED", "error_note": ""}
FAIL = {"status": "EXECUTION_FAILED", "error_note": "boom"}


def _plan(steps):
    return PlanProposal(plan_id="par-1", goal="demo", steps=tuple(steps))


A = PlanStep("a", "first", "SIMULATED")
B = PlanStep("b", "left", "SIMULATED", depends_on=("a",))
C = PlanStep("c", "right", "SIMULATED", depends_on=("a",))
D = PlanStep("d", "join", "SIMULATED", depends_on=("b", "c"))
DIAMOND = [A, B, C, D]


class Recorder:
    def __init__(self, fail=(), raise_on=(), results=None, delay=0.0):
        self.calls = []
        self.fail = set(fail)
        self.raise_on = set(raise_on)
        self.results = dict(results or {})
        self.delay = delay

    def run(self, step):
        self.calls.append(step.step_id)
        if self.delay:
            time.sleep(self.delay)
        if step.step_id in self.raise_on:
            raise RuntimeError("crashed")
        if step.step_id in self.results:
            return self.results[step.step_id]
        if step.step_id in self.fail:
            return dict(FAIL)
        return dict(OK)


class TestGovernedParallelExecutor(unittest.TestCase):
    def test_happy_path_waves_match_dependency_graph(self):
        rec = Recorder()
        res = GovernedParallelExecutor(rec.run, allowed_kinds=SIM_ONLY).execute(_plan(DIAMOND))
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(res["executed"], ["a", "b", "c", "d"])
        self.assertEqual(res["waves"], [["a"], ["b", "c"], ["d"]])
        self.assertEqual(res["failed_step"], "")
        self.assertEqual(res["skipped"], [])

    def test_step_results_carry_kind_and_step_id(self):
        rec = Recorder()
        res = GovernedParallelExecutor(rec.run, allowed_kinds=SIM_ONLY).execute(_plan(DIAMOND))
        for sid in ("a", "b", "c", "d"):
            self.assertEqual(res["step_results"][sid]["step_id"], sid)
            self.assertEqual(res["step_results"][sid]["executor_kind"], "SIMULATED")
            self.assertEqual(res["step_results"][sid]["status"], "EXECUTED")

    def test_failure_halts_later_waves_not_same_wave(self):
        rec = Recorder(fail={"b"})
        res = GovernedParallelExecutor(rec.run, allowed_kinds=SIM_ONLY).execute(_plan(DIAMOND))
        self.assertEqual(res["status"], "PARTIAL")
        self.assertEqual(res["failed_step"], "b")
        self.assertEqual(res["executed"], ["a", "c"])  # same-wave success recorded
        self.assertEqual(res["skipped"], ["d"])        # later wave never started
        self.assertEqual(res["waves"], [["a"], ["b", "c"]])
        self.assertEqual(rec.calls, ["a", "b", "c"])

    def test_run_step_exception_fail_closed(self):
        rec = Recorder(raise_on={"b"})
        res = GovernedParallelExecutor(rec.run, allowed_kinds=SIM_ONLY).execute(_plan(DIAMOND))
        self.assertEqual(res["status"], "PARTIAL")
        self.assertEqual(res["failed_step"], "b")
        self.assertEqual(res["step_results"]["b"]["status"],
                         "RUN_STEP_ERROR:RuntimeError")
        self.assertNotIn("d", res["step_results"])

    def test_non_dict_result_fail_closed(self):
        rec = Recorder(results={"b": "not-a-dict"})
        res = GovernedParallelExecutor(rec.run, allowed_kinds=SIM_ONLY).execute(_plan(DIAMOND))
        self.assertEqual(res["status"], "PARTIAL")
        self.assertEqual(res["step_results"]["b"]["status"], "BAD_RESULT_TYPE")

    def test_missing_status_fail_closed(self):
        rec = Recorder(results={"b": {"error_note": "no status here"}})
        res = GovernedParallelExecutor(rec.run, allowed_kinds=SIM_ONLY).execute(_plan(DIAMOND))
        self.assertEqual(res["step_results"]["b"]["status"], "NO_STATUS")
        self.assertEqual(res["failed_step"], "b")

    def test_plan_invalid_never_touches_run_step(self):
        rec = Recorder()
        bad = _plan([PlanStep("a", "d", "LOCAL_CMD")])
        res = GovernedParallelExecutor(rec.run, allowed_kinds=SIM_ONLY).execute(bad)
        self.assertEqual(res["status"], "PLAN_INVALID")
        self.assertEqual(rec.calls, [])

    def test_deterministic_recording_regardless_of_completion(self):
        # c finishes first, a last — recorded order must still be wave-sorted.
        lock = threading.Lock()
        order = []

        def run(step):
            with lock:
                order.append(step.step_id)
            time.sleep({"a": 0.06, "b": 0.03, "c": 0.0}[step.step_id])
            return dict(OK)

        plan = _plan([A, B, C])
        res = GovernedParallelExecutor(run, allowed_kinds=SIM_ONLY).execute(plan)
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(res["executed"], ["a", "b", "c"])
        self.assertEqual(order[-1], "c")  # c actually finished first

    def test_max_workers_one_still_executes_fully(self):
        rec = Recorder()
        res = GovernedParallelExecutor(rec.run, allowed_kinds=SIM_ONLY,
                                       max_workers=1).execute(_plan(DIAMOND))
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(res["executed"], ["a", "b", "c", "d"])

    def test_true_parallelism_barrier_proof(self):
        barrier = threading.Barrier(2, timeout=5)
        active = {"n": 0, "peak": 0}
        lock = threading.Lock()

        def run(step):
            with lock:
                active["n"] += 1
                active["peak"] = max(active["peak"], active["n"])
            try:
                barrier.wait()  # only passes if BOTH steps run concurrently
            finally:
                with lock:
                    active["n"] -= 1
            return dict(OK)

        plan = _plan([PlanStep("x", "x", "SIMULATED"),
                      PlanStep("y", "y", "SIMULATED")])
        res = GovernedParallelExecutor(run, allowed_kinds=SIM_ONLY).execute(plan)
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(active["peak"], 2)

    def test_failed_step_is_sorted_first_in_wave(self):
        rec = Recorder(fail={"b", "c"})
        res = GovernedParallelExecutor(rec.run, allowed_kinds=SIM_ONLY).execute(_plan(DIAMOND))
        self.assertEqual(res["failed_step"], "b")
        self.assertEqual(res["executed"], ["a"])

    def test_invalid_constructor(self):
        rec = Recorder()
        with self.assertRaises(ValueError):
            GovernedParallelExecutor("nope")
        with self.assertRaises(ValueError):
            GovernedParallelExecutor(rec.run, max_steps=0)
        with self.assertRaises(ValueError):
            GovernedParallelExecutor(rec.run, max_workers=0)


if __name__ == "__main__":
    unittest.main()
