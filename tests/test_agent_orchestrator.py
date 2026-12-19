import json
import tempfile
import unittest
from pathlib import Path

from omnia_dev_engine.trust_core_v1.agent_orchestrator import AgentOrchestrator
from omnia_dev_engine.trust_core_v1.agent_registry import (
    AgentProfile,
    AgentRegistryStore,
    GovernedAgentRegistry,
)
from omnia_dev_engine.trust_core_v1.collective_memory import (
    CollectiveMemoryStore,
    GovernedCollectiveMemory,
)
from omnia_dev_engine.trust_core_v1.governed_task_registry import (
    GovernedTaskRegistry,
    TaskRegistryStore,
)
from omnia_dev_engine.trust_core_v1.mission_memory import MissionMemoryBridge
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY = b"agent-orchestrator-test-key-0000000"[:32]
FIXED_TS = "2026-01-01T00:00:00+00:00"


def agent(agent_id: str, role: str) -> AgentProfile:
    return AgentProfile(agent_id=agent_id, role=role, created_at=FIXED_TS)


def _allow_memory(memory) -> None:
    memory.allow_writing()


class TestAgentOrchestrator(unittest.TestCase):
    def _setup(self, d: str, allow_tasks: bool = True, workers: tuple[str, ...] = ("worker-1",)):
        rt = GovernedRuntime(signing_key=KEY)
        agents = GovernedAgentRegistry(rt, AgentRegistryStore(Path(d) / "agents.jsonl"))
        agents.allow_registration()
        agents.register(execution_id="seed-planner", profile=agent("planner-1", "PLANNER"))
        for i, worker in enumerate(workers, start=1):
            agents.register(execution_id=f"seed-worker-{i}", profile=agent(worker, "WORKER"))
        tasks = GovernedTaskRegistry(rt, TaskRegistryStore(Path(d) / "tasks.jsonl"), agents)
        if allow_tasks:
            tasks.allow_all()
        memory = GovernedCollectiveMemory(rt, CollectiveMemoryStore(Path(d) / "memory.jsonl"))
        _allow_memory(memory)
        bridge = MissionMemoryBridge(memory)
        orch = AgentOrchestrator(agents=agents, tasks=tasks, bridge=bridge)
        return rt, orch, tasks, memory

    def test_green_mission_completes(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, orch, tasks, memory = self._setup(d)
            result = orch.run_mission("m-1", "ship feature", "planner-1", created_at=FIXED_TS)
            self.assertEqual(result["status"], "COMPLETED")
            self.assertEqual(result["worker_id"], "worker-1")
            self.assertEqual(set(result["steps"].values()), {"EXECUTED"})
            self.assertEqual(tasks.get("task:m-1")["status"], "COMPLETED")
            self.assertTrue(memory.has("mission:m-1"))
            self.assertTrue(tasks.verify_chain())
            rt.close()

    def test_default_deny_stops_at_create(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, orch, tasks, memory = self._setup(d, allow_tasks=False)
            result = orch.run_mission("m-2", "ship feature", "planner-1", created_at=FIXED_TS)
            self.assertEqual(result["status"], "STOPPED")
            self.assertEqual(result["stopped_reason"], "CREATE_BLOCKED")
            self.assertEqual(tasks.count(), 0)
            self.assertEqual(memory.count(), 0)
            rt.close()

    def test_non_planner_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, orch, tasks, memory = self._setup(d)
            with self.assertRaises(ValueError) as ctx:
                orch.run_mission("m-3", "ship feature", "worker-1", created_at=FIXED_TS)
            self.assertIn("ROLE_NOT_PERMITTED", str(ctx.exception))
            self.assertEqual(tasks.count(), 0)
            rt.close()

    def test_no_worker_stops_with_pending_task(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, orch, tasks, memory = self._setup(d, workers=())
            result = orch.run_mission("m-4", "ship feature", "planner-1", created_at=FIXED_TS)
            self.assertEqual(result["status"], "STOPPED")
            self.assertEqual(result["stopped_reason"], "NO_WORKER_AVAILABLE")
            self.assertEqual(tasks.get("task:m-4")["status"], "PENDING")
            self.assertEqual(memory.count(), 0)
            rt.close()

    def test_assign_rule_required_stops_mission(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, orch, tasks, memory = self._setup(d, allow_tasks=False)
            tasks.allow_creation()
            result = orch.run_mission("m-5", "ship feature", "planner-1", created_at=FIXED_TS)
            self.assertEqual(result["status"], "STOPPED")
            self.assertEqual(result["stopped_reason"], "ASSIGN_BLOCKED")
            self.assertEqual(tasks.get("task:m-5")["status"], "PENDING")
            rt.close()

    def test_rerun_stops_as_replay(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, orch, tasks, memory = self._setup(d)
            first = orch.run_mission("m-6", "ship feature", "planner-1", created_at=FIXED_TS)
            self.assertEqual(first["status"], "COMPLETED")
            second = orch.run_mission("m-6", "ship feature", "planner-1", created_at=FIXED_TS)
            self.assertEqual(second["status"], "STOPPED")
            self.assertEqual(second["stopped_reason"], "ALREADY_DONE")
            self.assertIn("DUPLICATE_TASK_ID", second["error_note"])
            self.assertEqual(memory.count(), 1)
            rt.close()

    def test_memory_summary_content(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, orch, tasks, memory = self._setup(d)
            orch.run_mission("m-7", "ship feature", "planner-1", created_at=FIXED_TS)
            entry = memory.get("mission:m-7")
            text = json.dumps(entry, default=str)
            self.assertIn("m-7", text)
            self.assertIn("EXECUTED", text)
            self.assertIn("complete", text)
            rt.close()

    def test_first_registered_worker_selected(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, orch, tasks, memory = self._setup(d, workers=("worker-a", "worker-b"))
            result = orch.run_mission("m-8", "ship feature", "planner-1", created_at=FIXED_TS)
            self.assertEqual(result["worker_id"], "worker-a")
            rt.close()

    def test_task_store_persists_completed(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, orch, tasks, memory = self._setup(d)
            orch.run_mission("m-9", "ship feature", "planner-1", created_at=FIXED_TS)
            rt.close()
            reloaded = TaskRegistryStore(Path(d) / "tasks.jsonl")
            record = reloaded.get("task:m-9")
            self.assertIsNotNone(record)
            self.assertEqual(record.status, "COMPLETED")
            self.assertEqual(record.assigned_to, "worker-1")
            self.assertTrue(reloaded.verify_chain())

    def test_no_bridge_still_completes(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt = GovernedRuntime(signing_key=KEY)
            agents = GovernedAgentRegistry(rt, AgentRegistryStore(Path(d) / "agents.jsonl"))
            agents.allow_registration()
            agents.register(execution_id="seed-planner", profile=agent("planner-1", "PLANNER"))
            agents.register(execution_id="seed-worker", profile=agent("worker-1", "WORKER"))
            tasks = GovernedTaskRegistry(rt, TaskRegistryStore(Path(d) / "tasks.jsonl"), agents)
            tasks.allow_all()
            orch = AgentOrchestrator(agents=agents, tasks=tasks, bridge=None)
            result = orch.run_mission("m-10", "ship feature", "planner-1", created_at=FIXED_TS)
            self.assertEqual(result["status"], "COMPLETED")
            self.assertEqual(result["memory_entry_id"], "")
            rt.close()


if __name__ == "__main__":
    unittest.main()
