# Port of the 14-test suite from the DEPRECATED tests/test_task_registry_v1.py
# (OMNIA queue step 059, 2026-12-30). Same test names and behavior; only the
# import target changed to the new omnia_dev_engine home. The deprecated legacy
# test file stays untouched per docs/OMNIA_LEGACY_TREE_DISPOSITION_20261229.md.

# Gradual merge into omnia_dev_engine is planned (queue step 056). Do NOT extend this file.
import tempfile
import unittest
from pathlib import Path

from omnia_dev_engine.trust_core_v1.task_lifecycle_registry_v1 import (
    TaskRegistry,
    TaskRegistryError,
    DuplicateTaskError,
    TaskNotFoundError,
    InvalidTaskTransition,
)


class TaskRegistryTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "task_test.db"
        self.registry = TaskRegistry(self.db_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def register(self, task_id="task-001", **kwargs):
        defaults = {
            "task_id": task_id,
            "objective": "Test objective",
            "requesting_agent_id": "agent-001",
        }
        defaults.update(kwargs)
        return self.registry.register_task(**defaults)

    def test_registration(self):
        task = self.register()
        self.assertEqual(task["state"], "RECEIVED")

    def test_duplicate_task_rejected(self):
        self.register()
        with self.assertRaises(DuplicateTaskError):
            self.register()

    def test_retrieval(self):
        self.register()
        self.assertEqual(
            self.registry.get_task("task-001")["objective"],
            "Test objective",
        )

    def test_listing(self):
        self.register("task-001")
        self.register("task-002")
        self.assertEqual(len(self.registry.list_tasks()), 2)

    def test_state_filter(self):
        self.register("task-001")
        self.register("task-002", state="UNKNOWN")
        self.assertEqual(
            len(self.registry.list_tasks(state="UNKNOWN")), 1
        )

    def test_update_objective_and_metadata(self):
        self.register()
        updated = self.registry.update_task(
            "task-001",
            objective="Updated objective",
            metadata={"priority": "high"},
        )
        self.assertEqual(updated["objective"], "Updated objective")
        self.assertEqual(updated["metadata"]["priority"], "high")

    def test_valid_state_transition(self):
        self.register()
        result = self.registry.transition_task("task-001", "PLANNED")
        self.assertEqual(result["state"], "PLANNED")

    def test_invalid_state_transition_rejected(self):
        self.register()
        with self.assertRaises(InvalidTaskTransition):
            self.registry.transition_task("task-001", "COMPLETED")

    def test_unknown_state_preserved(self):
        self.register(state="UNKNOWN")
        self.assertEqual(
            self.registry.get_task("task-001")["state"], "UNKNOWN"
        )
        with self.assertRaises(InvalidTaskTransition):
            self.registry.transition_task("task-001", "PLANNED")

    def test_authorized_state_is_not_authorization_proof(self):
        self.register(state="PLANNED")
        result = self.registry.transition_task(
            "task-001", "AUTHORIZED"
        )
        self.assertEqual(result["state"], "AUTHORIZED")
        self.assertNotIn("authorization_proof", result)

    def test_event_history(self):
        self.register()
        self.registry.transition_task("task-001", "PLANNED")
        history = self.registry.get_history("task-001")
        event_types = [event["event_type"] for event in history]
        self.assertIn("TASK_REGISTERED", event_types)
        self.assertIn("TASK_STATE_TRANSITION", event_types)

    def test_persistence_across_instances(self):
        self.register()
        second = TaskRegistry(self.db_path)
        self.assertEqual(
            second.get_task("task-001")["task_id"], "task-001"
        )

    def test_missing_task_rejected(self):
        with self.assertRaises(TaskNotFoundError):
            self.registry.get_task("missing-task")

    def test_invalid_metadata_rejected(self):
        with self.assertRaises(TaskRegistryError):
            self.register(metadata=["not", "an", "object"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
