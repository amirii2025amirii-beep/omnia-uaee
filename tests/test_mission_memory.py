import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from omnia_dev_engine.trust_core_v1.collective_memory import (
    CollectiveMemoryStore,
    GovernedCollectiveMemory,
)
from omnia_dev_engine.trust_core_v1.mission_memory import MissionMemoryBridge
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY = b"mission-memory-test-key-0000000000000"[:32]
FIXED_TS = "2026-01-01T00:00:00+00:00"


def mission_result(mission_id="m-1", **overrides) -> SimpleNamespace:
    base = dict(
        mission_id=mission_id, steps_planned=2, steps_executed=2,
        stopped_reason="COMPLETED", step_statuses={"s1": "EXECUTED"},
        evaluations_recorded=[],
    )
    base.update(overrides)
    return SimpleNamespace(**base)


class TestMissionMemoryBridge(unittest.TestCase):
    def _setup(self, d: str, allow: bool = True):
        rt = GovernedRuntime(signing_key=KEY)
        memory = GovernedCollectiveMemory(rt, CollectiveMemoryStore(Path(d) / "memory.jsonl"))
        if allow:
            memory.allow_writing()
        return rt, memory, MissionMemoryBridge(memory)

    def test_mission_recorded_with_signed_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, memory, bridge = self._setup(d)
            result = bridge.record_mission_result(
                execution_id="br-1", result=mission_result(), created_at=FIXED_TS)
            self.assertEqual(result["results"][0]["status"], "EXECUTED")
            self.assertTrue(memory.has("mission:m-1"))
            self.assertTrue(memory.verify_chain())
            rt.close()

    def test_summary_content_contains_outcome(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, memory, bridge = self._setup(d)
            bridge.record_mission_result(execution_id="br-2", result=mission_result(), created_at=FIXED_TS)
            stored = memory.get("mission:m-1")
            content = json.loads(stored["entry"]["content"])
            self.assertEqual(content["stopped_reason"], "COMPLETED")
            self.assertEqual(content["steps_executed"], 2)
            rt.close()

    def test_agent_attribution(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, memory, bridge = self._setup(d)
            bridge.record_mission_result(execution_id="br-3", result=mission_result(), created_at=FIXED_TS)
            self.assertEqual(len(memory.read("mission:m-1", agent_id="autopilot")), 1)
            self.assertEqual(len(memory.read("mission:m-1", agent_id="other")), 0)
            rt.close()

    def test_rerun_duplicate_entry_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, memory, bridge = self._setup(d)
            bridge.record_mission_result(execution_id="br-4", result=mission_result(), created_at=FIXED_TS)
            with self.assertRaises(ValueError) as ctx:
                bridge.record_mission_result(execution_id="br-5", result=mission_result(), created_at=FIXED_TS)
            self.assertIn("DUPLICATE_ENTRY_ID", str(ctx.exception))
            rt.close()

    def test_evaluations_recorded_as_separate_entries(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, memory, bridge = self._setup(d)
            result = mission_result(evaluations_recorded=["eval:m-1:s1"])
            bridge.record_mission_result(execution_id="br-6", result=result, created_at=FIXED_TS)
            self.assertTrue(memory.has("eval:eval:m-1:s1"))
            self.assertEqual(memory.count(), 2)
            self.assertTrue(memory.verify_chain())
            rt.close()

    def test_default_deny_returns_blocked_status(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, memory, bridge = self._setup(d, allow=False)
            result = bridge.record_mission_result(
                execution_id="br-7", result=mission_result(), created_at=FIXED_TS)
            self.assertEqual(result["results"][0]["status"], "BLOCKED_BY_GATE")
            self.assertEqual(memory.count(), 0)
            rt.close()

    def test_persistence_across_reload(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, memory, bridge = self._setup(d)
            bridge.record_mission_result(execution_id="br-8", result=mission_result(), created_at=FIXED_TS)
            rt.close()
            reloaded = CollectiveMemoryStore(Path(d) / "memory.jsonl")
            self.assertTrue(reloaded.has("mission:m-1"))
            prev = ""
            for stored in reloaded.entries():
                self.assertEqual(stored["prev_entry_hash"], prev)
                prev = stored["entry_hash"]


if __name__ == "__main__":
    unittest.main()
