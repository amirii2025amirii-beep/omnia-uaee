import tempfile
import unittest
from pathlib import Path

from omnia_dev_engine.trust_core_v1.autopilot import (
    GovernedAutopilot,
    MissionStep,
)
from omnia_dev_engine.trust_core_v1.evaluation_ledger import GovernedEvaluationLedger
from omnia_dev_engine.trust_core_v1.local_executor import LocalCommandExecutor
from omnia_dev_engine.trust_core_v1.model_gateway import GovernedModelGateway
from omnia_dev_engine.trust_core_v1.model_provider import ProviderDescriptor
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY = b"autopilot-test-key-000000000000000000000"[:32]


def _eval_step(step_id: str = "s1", prompt: str = "mission prompt") -> MissionStep:
    return MissionStep(step_id=step_id, kind="MODEL_EVALUATION", prompt=prompt, providers=("sim-a", "sim-b"))


def _cmd_step(step_id: str, argv: tuple[str, ...]) -> MissionStep:
    return MissionStep(step_id=step_id, kind="LOCAL_COMMAND", argv=argv)


class TestMissionStep(unittest.TestCase):
    def test_validation(self) -> None:
        with self.assertRaises(ValueError):
            MissionStep(step_id=" ", kind="MODEL_EVALUATION", prompt="p", providers=("a", "b"))
        with self.assertRaises(ValueError):
            MissionStep(step_id="s", kind="UNKNOWN_KIND")
        with self.assertRaises(ValueError):
            MissionStep(step_id="s", kind="MODEL_EVALUATION", prompt=" ", providers=("a", "b"))
        with self.assertRaises(ValueError):
            MissionStep(step_id="s", kind="MODEL_EVALUATION", prompt="p", providers=("a", "a"))
        with self.assertRaises(ValueError):
            MissionStep(step_id="s", kind="LOCAL_COMMAND", argv=())


class TestGovernedAutopilot(unittest.TestCase):
    def _stack(self, *, max_steps: int = 10):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        rt = GovernedRuntime(db_path=str(Path(tmp.name) / "ledger.sqlite3"), signing_key=KEY)
        gw = GovernedModelGateway(runtime=rt)
        gw.register_provider(ProviderDescriptor(
            provider_id="sim-a", kind="SIMULATED", model="sim-a-v1", endpoint="sim://a",
        ), allow=True)
        gw.register_provider(ProviderDescriptor(
            provider_id="sim-b", kind="SIMULATED", model="sim-b-v1", endpoint="sim://b",
        ), allow=True)
        ledger = GovernedEvaluationLedger(rt)
        ledger.allow_recording()
        autopilot = GovernedAutopilot(
            runtime=rt, gateway=gw, evaluation_ledger=ledger, max_steps=max_steps,
        )
        return rt, gw, ledger, autopilot

    def _allow_local_cmd(self, rt: GovernedRuntime) -> None:
        rt.register_executor("LOCAL_CMD", LocalCommandExecutor(working_dir="."))
        rt.add_rule(PolicyRule(
            rule_id="ALLOW-LOCAL-READONLY", action_type="LOCAL_CMD", risk_level="LOW",
            verdict="ALLOW", allowed_scopes=(), description="allow local commands",
        ))

    def test_evaluation_mission_completes(self) -> None:
        rt, _, _, autopilot = self._stack()
        result = autopilot.run_mission(mission_id="m1", steps=[_eval_step()])
        self.assertEqual(result.stopped_reason, "COMPLETED")
        self.assertEqual(result.steps_executed, 1)
        self.assertEqual(result.evaluations_recorded, 1)
        self.assertEqual(result.step_statuses, ("EXECUTED",))
        audit = rt.audit()
        self.assertTrue(audit["chain_valid"])
        self.assertTrue(audit["signatures_valid"])
        rt.close()

    def test_second_mission_not_replayed(self) -> None:
        rt, _, _, autopilot = self._stack()
        first = autopilot.run_mission(mission_id="m1", steps=[_eval_step()])
        second = autopilot.run_mission(mission_id="m2", steps=[_eval_step()])
        self.assertEqual(first.stopped_reason, "COMPLETED")
        self.assertEqual(second.stopped_reason, "COMPLETED")
        rt.close()

    def test_step_budget_enforced(self) -> None:
        rt, _, _, autopilot = self._stack(max_steps=2)
        result = autopilot.run_mission(
            mission_id="m1",
            steps=[_eval_step("s1"), _eval_step("s2"), _eval_step("s3")],
        )
        self.assertEqual(result.stopped_reason, "STEP_BUDGET_REACHED")
        self.assertEqual(result.steps_executed, 2)
        rt.close()

    def test_blocked_provider_stops_mission(self) -> None:
        rt, gw, _, autopilot = self._stack()
        gw.register_provider(ProviderDescriptor(
            provider_id="sim-c", kind="SIMULATED", model="sim-c-v1", endpoint="sim://c",
        ), allow=False)
        result = autopilot.run_mission(
            mission_id="m1",
            steps=[MissionStep(step_id="s1", kind="MODEL_EVALUATION", prompt="p", providers=("sim-a", "sim-c"))],
        )
        self.assertEqual(result.stopped_reason, "STEP_BLOCKED_BY_GATE")
        self.assertEqual(result.steps_executed, 1)
        self.assertEqual(result.step_statuses, ("BLOCKED_BY_GATE",))
        self.assertTrue(rt.audit()["chain_valid"])
        rt.close()

    def test_replayed_mission_stops_immediately(self) -> None:
        rt, _, _, autopilot = self._stack()
        autopilot.run_mission(mission_id="m1", steps=[_eval_step()])
        replay = autopilot.run_mission(mission_id="m1", steps=[_eval_step()])
        self.assertEqual(replay.step_statuses[0], "BLOCKED_BY_GATE")
        self.assertEqual(replay.stopped_reason, "STEP_BLOCKED_BY_GATE")
        rt.close()

    def test_local_command_step_executes(self) -> None:
        rt, _, _, autopilot = self._stack()
        self._allow_local_cmd(rt)
        result = autopilot.run_mission(mission_id="m1", steps=[_cmd_step("s1", ("uname",))])
        self.assertEqual(result.stopped_reason, "COMPLETED")
        self.assertEqual(result.steps_executed, 1)
        rt.close()

    def test_command_failure_stops_mission(self) -> None:
        rt, _, _, autopilot = self._stack()
        self._allow_local_cmd(rt)
        result = autopilot.run_mission(
            mission_id="m1",
            steps=[_cmd_step("s1", ("definitely-not-a-binary-xyz",)), _eval_step("s2")],
        )
        self.assertEqual(result.stopped_reason, "STEP_EXECUTION_FAILED")
        self.assertEqual(result.steps_executed, 1)
        self.assertTrue(rt.audit()["chain_valid"])
        rt.close()

    def test_mixed_mission(self) -> None:
        rt, _, _, autopilot = self._stack()
        self._allow_local_cmd(rt)
        result = autopilot.run_mission(
            mission_id="m1",
            steps=[_eval_step("s1"), _cmd_step("s2", ("uname",))],
        )
        self.assertEqual(result.stopped_reason, "COMPLETED")
        self.assertEqual(result.steps_executed, 2)
        self.assertEqual(result.evaluations_recorded, 1)
        rt.close()

    def test_mission_validation(self) -> None:
        _, _, _, autopilot = self._stack()
        with self.assertRaises(ValueError):
            autopilot.run_mission(mission_id=" ", steps=[_eval_step()])
        with self.assertRaises(ValueError):
            autopilot.run_mission(mission_id="m1", steps=[])


if __name__ == "__main__":
    unittest.main()
