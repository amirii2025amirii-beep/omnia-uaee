import tempfile
import unittest
from pathlib import Path

from omnia_dev_engine.trust_core_v1.agent_registry import (
    AgentProfile,
    AgentRegistryStore,
    GovernedAgentRegistry,
)
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime
from omnia_dev_engine.trust_core_v1.governed_task_registry import (
    GovernedTaskRegistry,
    TaskRecord,
    TaskRegistryStore,
)

KEY = b"task-registry-test-key-000000000000"[:32]
FIXED_TS = "2026-01-01T00:00:00+00:00"


def agent(agent_id: str, role: str) -> AgentProfile:
    return AgentProfile(agent_id=agent_id, role=role, created_at=FIXED_TS)


def task(task_id: str = "task-1", created_by: str = "planner-1") -> TaskRecord:
    return TaskRecord(task_id=task_id, title="implement feature", created_by=created_by, created_at=FIXED_TS)


class TestTaskRecord(unittest.TestCase):
    def test_rejects_bad_status(self) -> None:
        with self.assertRaises(ValueError):
            TaskRecord(task_id="t", title="x", created_by="p", status="DONE", created_at=FIXED_TS)

    def test_rejects_empty_id(self) -> None:
        with self.assertRaises(ValueError):
            TaskRecord(task_id="  ", title="x", created_by="p", created_at=FIXED_TS)


class TestGovernedTaskRegistry(unittest.TestCase):
    def _setup(self, d: str, allow: bool = True):
        rt = GovernedRuntime(signing_key=KEY)
        agents = GovernedAgentRegistry(rt, AgentRegistryStore(Path(d) / "agents.jsonl"))
        agents.allow_registration()
        agents.register(execution_id="seed-planner", profile=agent("planner-1", "PLANNER"))
        agents.register(execution_id="seed-worker", profile=agent("worker-1", "WORKER"))
        tasks = GovernedTaskRegistry(rt, TaskRegistryStore(Path(d) / "tasks.jsonl"), agents)
        if allow:
            tasks.allow_all()
        return rt, tasks, agents

    def test_create_task_executes_with_signed_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, tasks, agents = self._setup(d)
            result = tasks.create_task(execution_id="tk-1", task=task())
            self.assertEqual(result["status"], "EXECUTED")
            self.assertTrue(tasks.has("task-1"))
            self.assertEqual(result["stored"]["receipt_digest"], result["receipt"].output_digest)
            self.assertTrue(tasks.verify_chain())
            self.assertEqual(tasks.get("task-1")["status"], "PENDING")
            rt.close()

    def test_duplicate_task_id_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, tasks, agents = self._setup(d)
            tasks.create_task(execution_id="tk-2", task=task())
            with self.assertRaises(ValueError) as ctx:
                tasks.create_task(execution_id="tk-3", task=task())
            self.assertIn("DUPLICATE_TASK_ID", str(ctx.exception))
            self.assertEqual(tasks.count(), 1)
            rt.close()

    def test_default_deny_blocks_creation(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, tasks, agents = self._setup(d, allow=False)
            result = tasks.create_task(execution_id="tk-4", task=task())
            self.assertEqual(result["status"], "BLOCKED_BY_GATE")
            self.assertEqual(tasks.count(), 0)
            rt.close()

    def test_create_requires_planner_role(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, tasks, agents = self._setup(d)
            with self.assertRaises(ValueError) as ctx:
                tasks.create_task(execution_id="tk-5", task=task(created_by="worker-1"))
            self.assertIn("ROLE_NOT_PERMITTED:PLANNER:WORKER", str(ctx.exception))
            self.assertEqual(tasks.count(), 0)
            rt.close()

    def test_create_unknown_agent_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, tasks, agents = self._setup(d)
            with self.assertRaises(ValueError) as ctx:
                tasks.create_task(execution_id="tk-6", task=task(created_by="ghost"))
            self.assertIn("UNKNOWN_AGENT:ghost", str(ctx.exception))
            self.assertEqual(tasks.count(), 0)
            rt.close()

    def test_assign_requires_worker_role(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, tasks, agents = self._setup(d)
            tasks.create_task(execution_id="tk-7", task=task())
            with self.assertRaises(ValueError) as ctx:
                tasks.assign_task(execution_id="tk-8", task_id="task-1", worker_id="planner-1")
            self.assertIn("ROLE_NOT_PERMITTED:WORKER:PLANNER", str(ctx.exception))
            self.assertEqual(tasks.get("task-1")["status"], "PENDING")
            self.assertEqual(tasks.count(), 1)
            rt.close()

    def test_assign_unknown_task_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, tasks, agents = self._setup(d)
            with self.assertRaises(ValueError) as ctx:
                tasks.assign_task(execution_id="tk-9", task_id="nope", worker_id="worker-1")
            self.assertIn("UNKNOWN_TASK:nope", str(ctx.exception))
            rt.close()

    def test_assign_then_complete_by_worker(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, tasks, agents = self._setup(d)
            tasks.create_task(execution_id="tk-10", task=task())
            assigned = tasks.assign_task(execution_id="tk-11", task_id="task-1", worker_id="worker-1")
            self.assertEqual(assigned["status"], "EXECUTED")
            self.assertEqual(tasks.get("task-1")["status"], "ASSIGNED")
            completed = tasks.complete_task(execution_id="tk-12", task_id="task-1", worker_id="worker-1")
            self.assertEqual(completed["status"], "EXECUTED")
            self.assertEqual(tasks.get("task-1")["status"], "COMPLETED")
            self.assertTrue(tasks.verify_chain())
            rt.close()

    def test_complete_before_assign_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, tasks, agents = self._setup(d)
            tasks.create_task(execution_id="tk-13", task=task())
            with self.assertRaises(ValueError) as ctx:
                tasks.complete_task(execution_id="tk-14", task_id="task-1", worker_id="worker-1")
            self.assertIn("TASK_NOT_ASSIGNED", str(ctx.exception))
            rt.close()

    def test_replay_blocked_without_store_growth(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, tasks, agents = self._setup(d)
            tasks.create_task(execution_id="tk-15", task=task())
            result = tasks.create_task(execution_id="tk-15", task=task(task_id="task-2"))
            self.assertEqual(result["status"], "BLOCKED_BY_GATE")
            self.assertIn("DUPLICATE_EXECUTION_ID", result["error_note"])
            self.assertEqual(tasks.count(), 1)
            rt.close()

    def test_assignment_blocked_without_assign_rule(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt = GovernedRuntime(signing_key=KEY)
            agents = GovernedAgentRegistry(rt, AgentRegistryStore(Path(d) / "agents.jsonl"))
            agents.allow_registration()
            agents.register(execution_id="seed-planner", profile=agent("planner-1", "PLANNER"))
            agents.register(execution_id="seed-worker", profile=agent("worker-1", "WORKER"))
            tasks = GovernedTaskRegistry(rt, TaskRegistryStore(Path(d) / "tasks.jsonl"), agents)
            tasks.allow_creation()
            tasks.create_task(execution_id="tk-16", task=task())
            result = tasks.assign_task(execution_id="tk-17", task_id="task-1", worker_id="worker-1")
            self.assertEqual(result["status"], "BLOCKED_BY_GATE")
            self.assertEqual(tasks.get("task-1")["status"], "PENDING")
            rt.close()

    def test_persistence_and_tamper_detection(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, tasks, agents = self._setup(d)
            tasks.create_task(execution_id="tk-18", task=task())
            tasks.create_task(execution_id="tk-19", task=task(task_id="task-2"))
            rt.close()
            path = Path(d) / "tasks.jsonl"
            reloaded = TaskRegistryStore(path)
            self.assertEqual(reloaded.count(), 2)
            self.assertTrue(reloaded.verify_chain())
            lines = path.read_text(encoding="utf-8").splitlines()
            tampered = lines[0].replace('"PENDING"', '"ASSIGNED"')
            path.write_text("\n".join([tampered] + lines[1:]) + "\n", encoding="utf-8")
            self.assertFalse(TaskRegistryStore(path).verify_chain())




class TestMultiRoleAssignment(unittest.TestCase):
    def _setup(self, d: str):
        rt = GovernedRuntime(signing_key=KEY)
        agents = GovernedAgentRegistry(rt, AgentRegistryStore(Path(d) / "agents.jsonl"))
        agents.allow_registration()
        agents.register(execution_id="s1", profile=agent("planner-1", "PLANNER"))
        agents.register(execution_id="s2", profile=agent("worker-1", "WORKER"))
        agents.register(execution_id="s3", profile=agent("validator-1", "VALIDATOR"))
        tasks = GovernedTaskRegistry(rt, TaskRegistryStore(Path(d) / "tasks.jsonl"), agents)
        tasks.allow_all()
        return rt, tasks

    def test_assign_accepts_validator_role(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, tasks = self._setup(d)
            tasks.create_task(execution_id="tk-v1", task=task())
            result = tasks.assign_task(execution_id="tk-v2", task_id="task-1",
                                       worker_id="validator-1", allowed_roles=("VALIDATOR",))
            self.assertEqual(result["status"], "EXECUTED")
            rt.close()

    def test_assign_rejects_worker_for_validator_only(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, tasks = self._setup(d)
            tasks.create_task(execution_id="tk-v3", task=task())
            with self.assertRaises(ValueError) as ctx:
                tasks.assign_task(execution_id="tk-v4", task_id="task-1",
                                  worker_id="worker-1", allowed_roles=("VALIDATOR",))
            self.assertIn("ROLE_NOT_PERMITTED:VALIDATOR:WORKER", str(ctx.exception))
            rt.close()


if __name__ == "__main__":
    unittest.main()
