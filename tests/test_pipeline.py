import unittest

from omnia_dev_engine.trust_core_v1.pipeline import GovernedPipeline
from omnia_dev_engine.trust_core_v1.plan_schema import PlanProposal, PlanStep

CANNED_PLAN = {
    "plan_id": "p-1",
    "goal": "demo",
    "steps": [
        {"step_id": "s1", "description": "first", "executor_kind": "SIMULATED",
         "depends_on": []},
        {"step_id": "s2", "description": "second", "executor_kind": "SIMULATED",
         "depends_on": ["s1"]},
    ],
}
import json

BAD_KIND_PLAN = {
    "plan_id": "p-bad",
    "goal": "demo",
    "steps": [{"step_id": "x", "description": "d", "executor_kind": "LOCAL_CMD",
               "depends_on": []}],
}


class FakeWorld:
    """Fake model channel + step world.

    ask_script: list of strings or Exceptions returned/raised by ask calls.
    fail_steps: set of step_ids that fail (first execution only, unless
    fail_forever).
    """

    def __init__(self, ask_script, fail_steps=(), fail_forever=False):
        self.ask_script = list(ask_script)
        self.ask_prompts = []
        self.step_calls = []
        self.roll_calls = []
        self.fail_steps = set(fail_steps)
        self.fail_forever = fail_forever
        self.revised_plan = None

    def ask(self, prompt):
        self.ask_prompts.append(prompt)
        if "REPAIR_PLAN_AFTER_FAILURE" in prompt:
            if self.ask_script:
                item = self.ask_script.pop(0)
                if isinstance(item, Exception):
                    raise item
                return item
            if self.revised_plan:
                return json.dumps(self.revised_plan)
            return json.dumps(CANNED_PLAN)
        return json.dumps(CANNED_PLAN)

    def run(self, step):
        self.step_calls.append(step.step_id)
        if step.step_id in self.fail_steps and (self.fail_forever or
                                                self.step_calls.count(step.step_id) == 1):
            return {"status": "EXECUTION_FAILED", "error_note": "boom"}
        return {"status": "EXECUTED", "error_note": ""}

    def roll(self, step):
        self.roll_calls.append(step.step_id)
        return {"status": "EXECUTED", "error_note": ""}

    @staticmethod
    def revised_payload():
        return {
            "plan_id": "p-2",
            "goal": "demo",
            "steps": [
                {"step_id": "s2-fix", "description": "changed approach",
                 "executor_kind": "SIMULATED", "depends_on": []},
            ],
        }


SIM_ONLY = ("SIMULATED",)


class TestGovernedPipeline(unittest.TestCase):
    def test_happy_path_single_round(self):
        w = FakeWorld([])
        p = GovernedPipeline(w.ask, w.run, w.roll, allowed_kinds=SIM_ONLY)
        res = p.run("demo")
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(res["plan_id"], "p-1")
        self.assertEqual(len(res["rounds"]), 1)
        self.assertEqual(res["rounds"][0]["executed"], ["s1", "s2"])
        self.assertEqual(w.roll_calls, [])

    def test_failure_then_replan_success(self):
        w = FakeWorld([], fail_steps={"s2"})
        w.revised_plan = FakeWorld.revised_payload()
        p = GovernedPipeline(w.ask, w.run, w.roll, allowed_kinds=SIM_ONLY)
        res = p.run("demo")
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(len(res["rounds"]), 2)
        self.assertEqual(res["rounds"][0]["status"], "PARTIAL")
        self.assertEqual(res["rounds"][0]["failed_step"], "s2")
        self.assertEqual(res["rounds"][1]["plan_id"], "p-2")
        self.assertEqual(res["rounds"][1]["executed"], ["s2-fix"])
        self.assertIn("REPAIR_PLAN_AFTER_FAILURE", w.ask_prompts[-1])

    def test_rolled_back_triggers_repair(self):
        w = FakeWorld([], fail_steps={"s2"})
        w.revised_plan = FakeWorld.revised_payload()
        p = GovernedPipeline(w.ask, w.run, w.roll, allowed_kinds=SIM_ONLY,
                             reversible_steps=("s1",))
        res = p.run("demo")
        self.assertEqual(res["rounds"][0]["status"], "ROLLED_BACK")
        self.assertEqual(res["rounds"][0]["rolled_back"], ["s1"])
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(w.roll_calls, ["s1"])

    def test_replan_failure_stops(self):
        w = FakeWorld(["garbage"], fail_steps={"s2"})  # script -> repair ask
        p = GovernedPipeline(w.ask, w.run, w.roll, allowed_kinds=SIM_ONLY,
                             replan_attempts=1)
        res = p.run("demo")
        self.assertEqual(res["status"], "REPLAN_FAILED")
        self.assertEqual(res["rounds"][-1]["status"], "REPLAN_FAILED")
        self.assertIn("PARSE_FAILED", res["rounds"][-1]["last_error"])

    def test_repair_rounds_zero_never_repairs(self):
        w = FakeWorld([], fail_steps={"s2"}, fail_forever=True)
        p = GovernedPipeline(w.ask, w.run, w.roll, allowed_kinds=SIM_ONLY,
                             max_repair_rounds=0)
        res = p.run("demo")
        self.assertEqual(len(res["rounds"]), 1)
        self.assertEqual(res["status"], "PARTIAL")
        self.assertEqual(len(w.ask_prompts), 1)

    def test_round_cap_enforced(self):
        w = FakeWorld([], fail_steps={"s2", "s2-fix"}, fail_forever=True)
        w.revised_plan = FakeWorld.revised_payload()
        p = GovernedPipeline(w.ask, w.run, w.roll, allowed_kinds=SIM_ONLY,
                             max_repair_rounds=2)
        res = p.run("demo")
        self.assertEqual(len(res["rounds"]), 3)
        self.assertEqual(res["rounds"][1]["plan_id"], "p-2")
        self.assertEqual(res["status"], "PARTIAL")

    def test_plan_invalid_never_repairs(self):
        # The planner validates with ALL executor kinds (its own policy), so a
        # bad-kind plan passes planning and is caught at the workflow round.
        # The pipeline must stop on PLAN_INVALID with NO repair attempt.
        w = FakeWorld([])

        def ask(prompt):
            return json.dumps(BAD_KIND_PLAN)

        p = GovernedPipeline(ask, w.run, w.roll, allowed_kinds=SIM_ONLY,
                             max_repair_rounds=3)
        res = p.run("demo")
        self.assertEqual(res["status"], "PLAN_INVALID")
        self.assertEqual(len(res["rounds"]), 1)
        self.assertEqual(res["rounds"][0]["status"], "PLAN_INVALID")
        self.assertEqual(w.step_calls, [])

    def test_ask_failure_plan_invalid(self):
        w = FakeWorld([])

        def ask(prompt):
            raise RuntimeError("net down")

        p = GovernedPipeline(ask, w.run, w.roll, allowed_kinds=SIM_ONLY)
        res = p.run("demo")
        self.assertEqual(res["status"], "PLAN_INVALID")
        self.assertEqual(res["rounds"], [])
        self.assertEqual(w.step_calls, [])

    def test_repair_plan_invalid_kind_stops(self):
        # The replanner itself fails closed: a repair plan with a disallowed
        # kind never reaches execution; pipeline reports REPLAN_FAILED.
        w = FakeWorld([], fail_steps={"s2"})
        w.revised_plan = {
            "plan_id": "p-3",
            "goal": "demo",
            "steps": [{"step_id": "y", "description": "d",
                       "executor_kind": "LOCAL_CMD", "depends_on": []}],
        }
        p = GovernedPipeline(w.ask, w.run, w.roll, allowed_kinds=SIM_ONLY)
        res = p.run("demo")
        self.assertEqual(res["status"], "REPLAN_FAILED")
        self.assertEqual(len(res["rounds"]), 2)
        self.assertEqual(res["rounds"][1]["status"], "REPLAN_FAILED")
        self.assertIn("PLAN_INVALID", res["rounds"][1]["last_error"])
        self.assertEqual(w.step_calls, ["s1", "s2"])

    def test_invalid_constructor(self):
        w = FakeWorld([])
        with self.assertRaises(ValueError):
            GovernedPipeline("nope", w.run, w.roll)
        with self.assertRaises(ValueError):
            GovernedPipeline(w.ask, "nope", w.roll)
        with self.assertRaises(ValueError):
            GovernedPipeline(w.ask, w.run, "nope")
        with self.assertRaises(ValueError):
            GovernedPipeline(w.ask, w.run, w.roll, max_repair_rounds=-1)
        with self.assertRaises(ValueError):
            GovernedPipeline(w.ask, w.run, w.roll, max_steps=0)

    def test_round_records_carry_rollback_info(self):
        w = FakeWorld([], fail_steps={"s2"})
        w.revised_plan = FakeWorld.revised_payload()
        p = GovernedPipeline(w.ask, w.run, w.roll, allowed_kinds=SIM_ONLY,
                             reversible_steps=("s1",))
        res = p.run("demo")
        self.assertEqual(res["rounds"][0]["recovery_status"], "FULL")
        self.assertEqual(res["rounds"][0]["rollback_failed"], [])
        self.assertEqual(res["rounds"][0]["failed_step"], "s2")
        self.assertEqual(res["rounds"][0]["skipped"], [])  # s2 failed, none after

    def test_no_repair_after_full_success_round_two(self):
        w = FakeWorld([], fail_steps={"s2"})
        w.revised_plan = FakeWorld.revised_payload()
        p = GovernedPipeline(w.ask, w.run, w.roll, allowed_kinds=SIM_ONLY)
        res = p.run("demo")
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual([r["status"] for r in res["rounds"]],
                         ["PARTIAL", "EXECUTED"])
        self.assertEqual(len(w.step_calls), 3)


if __name__ == "__main__":
    unittest.main()
