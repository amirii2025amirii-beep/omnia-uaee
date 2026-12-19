import json
import unittest

from omnia_dev_engine.trust_core_v1.plan_schema import PlanProposal, PlanStep
from omnia_dev_engine.trust_core_v1.replanner import GovernedReplanner, _extract_json_payload

S1 = PlanStep("s1", "first", "SIMULATED")
S2 = PlanStep("s2", "second", "SIMULATED", depends_on=("s1",))
S3 = PlanStep("s3", "third", "SIMULATED", depends_on=("s2",))


def _plan(steps=(S1, S2, S3)):
    return PlanProposal(plan_id="p-1", goal="demo", steps=tuple(steps))


def _payload(steps, plan_id="p-1-r"):
    return {
        "plan_id": plan_id,
        "goal": "demo",
        "steps": [
            {"step_id": s.step_id, "description": s.description,
             "executor_kind": s.executor_kind, "depends_on": list(s.depends_on)}
            for s in steps
        ],
    }


class FakeAsk:
    def __init__(self, script):
        self.script = list(script)
        self.prompts = []
        self.n = 0

    def __call__(self, prompt):
        self.n += 1
        self.prompts.append(prompt)
        item = self.script.pop(0) if self.script else self.script
        if isinstance(item, Exception):
            raise item
        return item


REVISED = json.dumps(_payload([
    PlanStep("s2-fix", "retry differently", "SIMULATED"),
    PlanStep("s3", "third", "SIMULATED", depends_on=("s2-fix",)),
]))


class TestExtractJsonPayload(unittest.TestCase):
    def test_plain_and_embedded_json(self):
        self.assertEqual(_extract_json_payload('{"a": 1}'), {"a": 1})
        self.assertEqual(_extract_json_payload('noise {"a": 1} tail'), {"a": 1})
        with self.assertRaises(ValueError):
            _extract_json_payload("no json here")
        with self.assertRaises(ValueError):
            _extract_json_payload("")
        with self.assertRaises(ValueError):
            _extract_json_payload("[1, 2]")


class TestGovernedReplanner(unittest.TestCase):
    def test_first_attempt_ok(self):
        ask = FakeAsk([REVISED])
        res = GovernedReplanner(ask).replan(
            _plan(), executed=["s1"], failed_step="s2", error_note="boom")
        self.assertEqual(res["status"], "REPLAN_OK")
        self.assertEqual(res["plan"].plan_id, "p-1-r")
        self.assertEqual([a["status"] for a in res["attempts"]], ["REPLAN_OK"])
        self.assertEqual(ask.n, 1)

    def test_prompt_carries_failure_context(self):
        ask = FakeAsk([REVISED])
        GovernedReplanner(ask).replan(
            _plan(), executed=["s1"], failed_step="s2",
            error_note="EXECUTION_ERROR:Boom", skipped=["s3"])
        ctx = json.loads(ask.prompts[0])["context"]
        self.assertEqual(ctx["executed_steps"], ["s1"])
        self.assertEqual(ctx["failed_step"], "s2")
        self.assertEqual(ctx["failed_error_note"], "EXECUTION_ERROR:Boom")
        self.assertEqual(ctx["skipped_steps"], ["s3"])
        self.assertEqual(len(ctx["original_steps"]), 3)
        self.assertTrue(any("executed_steps" in c for c in ctx["constraints"]))

    def test_parse_failure_then_success(self):
        ask = FakeAsk(["not json at all", REVISED])
        res = GovernedReplanner(ask).replan(
            _plan(), executed=["s1"], failed_step="s2")
        self.assertEqual(res["status"], "REPLAN_OK")
        self.assertEqual(len(res["attempts"]), 2)
        self.assertEqual(res["attempts"][0]["status"], "PARSE_FAILED")

    def test_all_attempts_fail(self):
        ask = FakeAsk(["garbage", "also garbage"])
        res = GovernedReplanner(ask).replan(
            _plan(), executed=["s1"], failed_step="s2")
        self.assertEqual(res["status"], "REPLAN_FAILED")
        self.assertIsNone(res["plan"])
        self.assertEqual(len(res["attempts"]), 2)
        self.assertIn("PARSE_FAILED", res["last_error"])

    def test_attempt_cap_respected(self):
        ask = FakeAsk([ValueError("net down"), REVISED])
        res = GovernedReplanner(ask, max_attempts=1).replan(
            _plan(), executed=["s1"], failed_step="s2")
        self.assertEqual(res["status"], "REPLAN_FAILED")
        self.assertEqual(ask.n, 1)
        self.assertEqual(res["attempts"][0]["error_note"],
                         "ASK_FAILED:ValueError")

    def test_reused_executed_step_rejected(self):
        bad = json.dumps(_payload([
            PlanStep("s1", "again", "SIMULATED"),
            PlanStep("s2-fix", "retry", "SIMULATED"),
        ]))
        ask = FakeAsk([bad])
        res = GovernedReplanner(ask, max_attempts=1).replan(
            _plan(), executed=["s1"], failed_step="s2")
        self.assertEqual(res["status"], "REPLAN_FAILED")
        self.assertEqual(res["last_error"], "REUSED_EXECUTED_STEP:s1")

    def test_validator_invalid_plan_rejected(self):
        bad = json.dumps(_payload([PlanStep("x", "d", "LOCAL_CMD")]))
        ask = FakeAsk([bad])
        res = GovernedReplanner(ask, max_attempts=1).replan(
            _plan(), executed=["s1"], failed_step="s2")
        self.assertEqual(res["status"], "REPLAN_FAILED")
        self.assertEqual(res["last_error"], "PLAN_INVALID")

    def test_empty_revised_plan_rejected(self):
        ask = FakeAsk([json.dumps(_payload([]))])
        res = GovernedReplanner(ask, max_attempts=1).replan(
            _plan(), executed=["s1"], failed_step="s2")
        self.assertEqual(res["status"], "REPLAN_FAILED")
        self.assertEqual(res["last_error"], "PLAN_INVALID")

    def test_failed_step_may_be_reattempted(self):
        retry = json.dumps(_payload([
            PlanStep("s2", "retry differently", "SIMULATED"),
            PlanStep("s3", "third", "SIMULATED", depends_on=("s2",)),
        ]))
        ask = FakeAsk([retry])
        res = GovernedReplanner(ask).replan(
            _plan(), executed=["s1"], failed_step="s2")
        self.assertEqual(res["status"], "REPLAN_OK")

    def test_invalid_constructor_and_args(self):
        with self.assertRaises(ValueError):
            GovernedReplanner("nope")
        with self.assertRaises(ValueError):
            GovernedReplanner(lambda p: REVISED, max_attempts=0)
        with self.assertRaises(ValueError):
            GovernedReplanner(lambda p: REVISED).replan("not-a-plan", executed=[],
                                                        failed_step="s1")

    def test_skipped_defaults_empty(self):
        ask = FakeAsk([REVISED])
        res = GovernedReplanner(ask).replan(
            _plan(), executed=["s1"], failed_step="s2")
        ctx = json.loads(ask.prompts[0])["context"]
        self.assertEqual(ctx["skipped_steps"], [])
        self.assertEqual(res["status"], "REPLAN_OK")


if __name__ == "__main__":
    unittest.main()
