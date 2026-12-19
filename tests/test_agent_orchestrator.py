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


def agent_with_caps(agent_id: str, role: str, caps: tuple[str, ...]) -> AgentProfile:
    return AgentProfile(agent_id=agent_id, role=role, created_at=FIXED_TS, capabilities=caps)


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




class TestCapabilitiesAndReport(unittest.TestCase):
    def _setup(self, d: str, bridge: bool = True):
        rt = GovernedRuntime(signing_key=KEY)
        agents = GovernedAgentRegistry(rt, AgentRegistryStore(Path(d) / "agents.jsonl"))
        agents.allow_registration()
        agents.register(execution_id="s1", profile=agent("planner-1", "PLANNER"))
        agents.register(execution_id="s2", profile=agent_with_caps("worker-a", "WORKER", ("run",)))
        agents.register(execution_id="s3", profile=agent_with_caps("worker-b", "WORKER", ("deploy",)))
        tasks = GovernedTaskRegistry(rt, TaskRegistryStore(Path(d) / "tasks.jsonl"), agents)
        tasks.allow_all()
        memory = GovernedCollectiveMemory(rt, CollectiveMemoryStore(Path(d) / "memory.jsonl"))
        memory.allow_writing()
        orch = AgentOrchestrator(
            agents=agents, tasks=tasks,
            bridge=MissionMemoryBridge(memory) if bridge else None,
        )
        return rt, orch, tasks, memory

    def test_capable_worker_selected(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, orch, tasks, memory = self._setup(d)
            result = orch.run_mission("m-c1", "deploy build", "planner-1",
                                      created_at=FIXED_TS, required_capabilities=("deploy",))
            self.assertEqual(result["status"], "COMPLETED")
            self.assertEqual(result["worker_id"], "worker-b")
            rt.close()

    def test_no_capable_worker_stops_with_pending_task(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, orch, tasks, memory = self._setup(d)
            result = orch.run_mission("m-c2", "k8s rollout", "planner-1",
                                      created_at=FIXED_TS, required_capabilities=("k8s",))
            self.assertEqual(result["status"], "STOPPED")
            self.assertEqual(result["stopped_reason"], "NO_CAPABLE_WORKER")
            self.assertEqual(tasks.get("task:m-c2")["status"], "PENDING")
            self.assertEqual(memory.count(), 0)
            rt.close()

    def test_report_after_green_run(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, orch, tasks, memory = self._setup(d)
            orch.run_mission("m-c3", "ship feature", "planner-1", created_at=FIXED_TS)
            report = orch.mission_report("m-c3")
            self.assertTrue(report["exists"])
            self.assertEqual(report["task_status"], "COMPLETED")
            self.assertEqual(report["assigned_to"], "worker-a")
            self.assertTrue(report["memory_recorded"])
            rt.close()

    def test_report_unknown_mission(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, orch, tasks, memory = self._setup(d)
            report = orch.mission_report("m-none")
            self.assertFalse(report["exists"])
            self.assertIsNone(report["task_status"])
            self.assertFalse(report["memory_recorded"])
            rt.close()

    def test_report_without_bridge(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, orch, tasks, memory = self._setup(d, bridge=False)
            orch.run_mission("m-c4", "ship feature", "planner-1", created_at=FIXED_TS)
            report = orch.mission_report("m-c4")
            self.assertEqual(report["task_status"], "COMPLETED")
            self.assertFalse(report["memory_recorded"])
            rt.close()




class TestValidationLoop(unittest.TestCase):
    def _setup(self, d: str, with_validator: bool = True):
        rt = GovernedRuntime(signing_key=KEY)
        agents = GovernedAgentRegistry(rt, AgentRegistryStore(Path(d) / "agents.jsonl"))
        agents.allow_registration()
        agents.register(execution_id="s1", profile=agent("planner-1", "PLANNER"))
        agents.register(execution_id="s2", profile=agent("worker-1", "WORKER"))
        if with_validator:
            agents.register(execution_id="s3", profile=agent("validator-1", "VALIDATOR"))
        tasks = GovernedTaskRegistry(rt, TaskRegistryStore(Path(d) / "tasks.jsonl"), agents)
        tasks.allow_all()
        memory = GovernedCollectiveMemory(rt, CollectiveMemoryStore(Path(d) / "memory.jsonl"))
        memory.allow_writing()
        orch = AgentOrchestrator(agents=agents, tasks=tasks, bridge=MissionMemoryBridge(memory))
        return rt, orch, tasks, memory

    def test_validated_mission_completes(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, orch, tasks, memory = self._setup(d)
            result = orch.run_mission("m-v1", "ship feature", "planner-1",
                                      created_at=FIXED_TS, validate=True)
            self.assertEqual(result["status"], "COMPLETED")
            self.assertEqual(result["steps"]["validate_complete"], "EXECUTED")
            self.assertTrue(tasks.has("task:validate:m-v1"))
            self.assertEqual(tasks.get("task:validate:m-v1")["status"], "COMPLETED")
            self.assertTrue(memory.has("mission:m-v1"))
            rt.close()

    def test_validation_without_validator_stops(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, orch, tasks, memory = self._setup(d, with_validator=False)
            result = orch.run_mission("m-v2", "ship feature", "planner-1",
                                      created_at=FIXED_TS, validate=True)
            self.assertEqual(result["status"], "STOPPED")
            self.assertEqual(result["stopped_reason"], "NO_VALIDATOR_AVAILABLE")
            self.assertEqual(tasks.get("task:m-v2")["status"], "COMPLETED")
            self.assertEqual(memory.count(), 0)
            rt.close()

    def test_validation_is_opt_in(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, orch, tasks, memory = self._setup(d)
            result = orch.run_mission("m-v3", "ship feature", "planner-1", created_at=FIXED_TS)
            self.assertEqual(result["status"], "COMPLETED")
            self.assertNotIn("validate_complete", result["steps"])
            rt.close()


if __name__ == "__main__":
    unittest.main()
