import json
import unittest

from omnia_dev_engine.trust_core_v1.governed_planner import (
    GovernedPlanner,
    _extract_json,
)

GOOD_PLAN = {
    "plan_id": "plan-1",
    "goal": "demo",
    "created_at": "2026-01-01T00:00:00+00:00",
    "steps": [
        {"step_id": "s1", "description": "fetch", "executor_kind": "SIMULATED", "depends_on": []},
        {"step_id": "s2", "description": "use", "executor_kind": "HTTP", "depends_on": ["s1"]},
    ],
}


def _seq(responses):
    it = iter(responses)
    calls = []

    def ask(prompt):
        calls.append(prompt)
        return next(it)

    ask.calls = calls
    return ask


class TestGovernedPlanner(unittest.TestCase):
    def test_valid_plan_first_try(self):
        ask = _seq([json.dumps(GOOD_PLAN)])
        res = GovernedPlanner(ask).propose("demo goal")
        self.assertEqual(res["status"], "PLAN_OK")
        self.assertEqual(res["attempts"], 1)
        self.assertEqual(res["plan"].plan_id, "plan-1")
        self.assertTrue(res["report"]["valid"])

    def test_correction_after_invalid_kind(self):
        bad = json.dumps(GOOD_PLAN)  # will be mutated below
        obj = json.loads(bad)
        obj["steps"][1]["executor_kind"] = "SHELL"
        good = json.dumps(GOOD_PLAN)
        ask = _seq([json.dumps(obj), good])
        res = GovernedPlanner(ask).propose("demo goal")
        self.assertEqual(res["status"], "PLAN_OK")
        self.assertEqual(res["attempts"], 2)
        self.assertIn("bad_kinds", ask.calls[1])

    def test_all_attempts_fail(self):
        bad = dict(GOOD_PLAN)
        bad["steps"] = [{"step_id": "s1", "description": "x", "executor_kind": "SHELL", "depends_on": []}]
        ask = _seq([json.dumps(bad)] * 3)
        res = GovernedPlanner(ask, max_attempts=3).propose("g")
        self.assertEqual(res["status"], "PLAN_INVALID")
        self.assertEqual(res["attempts"], 3)
        self.assertIsNone(res["plan"])

    def test_non_json_output_retried(self):
        ask = _seq(["I am sorry, I cannot do that.", json.dumps(GOOD_PLAN)])
        res = GovernedPlanner(ask).propose("g")
        self.assertEqual(res["status"], "PLAN_OK")
        self.assertEqual(res["attempts"], 2)

    def test_fenced_json_accepted(self):
        fenced = "Here is the plan:\n```json\n" + json.dumps(GOOD_PLAN) + "\n```"
        ask = _seq([fenced])
        res = GovernedPlanner(ask).propose("g")
        self.assertEqual(res["status"], "PLAN_OK")
        self.assertEqual(res["attempts"], 1)

    def test_ask_exception_fails_closed(self):
        def boom(prompt):
            raise RuntimeError("provider down")

        res = GovernedPlanner(boom).propose("g")
        self.assertEqual(res["status"], "PLAN_INVALID")
        self.assertIn("ASK_FAILED", res["last_error"])

    def test_prompt_contains_allowed_kinds_and_goal(self):
        ask = _seq(["{}"])
        GovernedPlanner(ask, max_attempts=1).propose("my special goal")
        self.assertIn("SIMULATED", ask.calls[0])
        self.assertIn("my special goal", ask.calls[0])
        self.assertIn("executor_kind", ask.calls[0])

    def test_bounded_attempts_respected(self):
        bad = dict(GOOD_PLAN)
        bad["steps"] = []
        ask = _seq(["{}"] * 10)
        res = GovernedPlanner(ask, max_attempts=2).propose("g")
        self.assertEqual(res["attempts"], 2)
        self.assertEqual(len(ask.calls), 2)

    def test_extract_json_rejects_garbage(self):
        with self.assertRaises(ValueError):
            _extract_json("no json here at all")

    def test_extract_json_fenced(self):
        obj = _extract_json('```json\n{"a": 1}\n```')
        self.assertEqual(obj, {"a": 1})

    def test_invalid_constructor(self):
        with self.assertRaises(ValueError):
            GovernedPlanner("not callable")
        with self.assertRaises(ValueError):
            GovernedPlanner(lambda p: "", max_attempts=0)


if __name__ == "__main__":
    unittest.main()
