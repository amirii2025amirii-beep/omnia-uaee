"""Queue step 059: task registry legacy intent ported to the omnia API.

The legacy SQLite registry is preserved unchanged. These tests re-express
its intent against the in-memory omnia TaskRegistry and pin semantic gaps
instead of silently claiming equivalent behavior.
"""
from __future__ import annotations

import unittest

from omnia_dev_engine.trust_core_v1.task_registry import (
    ALLOWED_TASK_STATES,
    TaskRegistry,
)
from omnia_dev_engine.trust_core_v1.universal_data_model import Task

TS = "2026-12-30T00:00:00+00:00"
TS_NEXT = "2026-12-30T00:01:00+00:00"


def _task(task_id="task-001", **kwargs):
    values = dict(
        task_id=task_id,
        objective="Test objective",
        created_at=TS,
    )
    values.update(kwargs)
    return Task(**values)


class TaskRegistryOmniaMergeTests(unittest.TestCase):
    def setUp(self):
        self.registry = TaskRegistry()

    def test_registration_seeds_initial_checkpoint(self):
        task = self.registry.create_task(_task())
        self.assertEqual(task.status, "CREATED")
        history = self.registry.checkpoints("task-001")
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0].status, "CREATED")
        self.assertEqual(history[0].progress_note, "TASK_CREATED")

    def test_duplicate_task_rejected(self):
        self.registry.create_task(_task())
        with self.assertRaises(ValueError):
            self.registry.create_task(_task())

    def test_retrieval_returns_registered_fields(self):
        self.registry.create_task(_task(metadata={"priority": "high"}))
        task = self.registry.get_task("task-001")
        self.assertEqual(task.objective, "Test objective")
        self.assertEqual(task.metadata["priority"], "high")

    def test_listing_via_subtasks(self):
        self.registry.create_task(_task("task-root"))
        self.registry.create_task(
            _task("task-001", parent_task_id="task-root")
        )
        self.registry.create_task(
            _task("task-002", parent_task_id="task-root")
        )
        self.assertEqual(
            [task.task_id for task in self.registry.subtasks("task-root")],
            ["task-001", "task-002"],
        )

    def test_state_filter_gap_is_explicit(self):
        self.assertFalse(hasattr(self.registry, "list_tasks"))
        self.registry.create_task(_task("task-001"))
        self.registry.create_task(_task("task-002", status="COMPLETED"))
        self.assertEqual(
            self.registry.get_task("task-002").status,
            "COMPLETED",
        )

    def test_metadata_checkpoint_update_and_objective_gap(self):
        self.assertFalse(hasattr(self.registry, "update_task"))
        self.registry.create_task(_task())
        updated = self.registry.record_checkpoint(
            "task-001",
            "cp-1",
            TS_NEXT,
            "CHECKPOINTED",
            progress_note="UPDATED",
            artifact_ref="ckpt://task-001-cp-1",
        )
        self.assertEqual(updated.objective, "Test objective")
        self.assertEqual(updated.metadata["last_checkpoint_at"], TS_NEXT)
        self.assertEqual(updated.checkpoint_ref, "ckpt://task-001-cp-1")

    def test_valid_assignment_transition(self):
        self.registry.create_task(_task())
        updated = self.registry.assign_agent(
            "task-001", "agent-001", TS_NEXT
        )
        self.assertEqual(updated.status, "ASSIGNED")
        self.assertEqual(updated.assigned_agent_id, "agent-001")
        self.assertEqual(updated.metadata["assigned_at"], TS_NEXT)

    def test_invalid_status_and_transition_gap(self):
        with self.assertRaises(ValueError):
            self.registry.create_task(_task(status="NOT_A_STATE"))
        self.registry.create_task(_task())
        self.registry.record_checkpoint(
            "task-001", "cp-complete", TS_NEXT, "COMPLETED"
        )
        restarted = self.registry.record_checkpoint(
            "task-001", "cp-restart", TS_NEXT, "IN_PROGRESS"
        )
        self.assertEqual(restarted.status, "IN_PROGRESS")

    def test_unknown_status_is_not_preserved_by_registry(self):
        task = _task(status="UNKNOWN")
        self.assertEqual(task.status, "UNKNOWN")
        with self.assertRaises(ValueError):
            self.registry.create_task(task)

    def test_authorized_status_is_not_authorization_proof(self):
        self.assertNotIn("AUTHORIZED", ALLOWED_TASK_STATES)
        task = _task(status="AUTHORIZED")
        self.assertFalse(hasattr(task, "authorization_proof"))
        with self.assertRaises(ValueError):
            self.registry.create_task(task)

    def test_checkpoint_event_history(self):
        self.registry.create_task(_task())
        self.registry.record_checkpoint(
            "task-001",
            "cp-1",
            TS_NEXT,
            "IN_PROGRESS",
            progress_note="WORK_STARTED",
        )
        history = self.registry.checkpoints("task-001")
        self.assertEqual(
            [record.progress_note for record in history],
            ["TASK_CREATED", "WORK_STARTED"],
        )
        self.assertEqual(
            [record.status for record in history],
            ["CREATED", "IN_PROGRESS"],
        )

    def test_persistence_gap_is_explicit(self):
        self.registry.create_task(_task())
        second = TaskRegistry()
        with self.assertRaises(KeyError):
            second.get_task("task-001")

    def test_missing_task_rejected(self):
        with self.assertRaises(KeyError):
            self.registry.get_task("missing-task")
        with self.assertRaises(KeyError):
            self.registry.record_checkpoint(
                "missing-task", "cp-1", TS_NEXT, "IN_PROGRESS"
            )
        with self.assertRaises(KeyError):
            self.registry.checkpoints("missing-task")

    def test_invalid_metadata_gap_is_explicit(self):
        task = self.registry.create_task(
            _task(metadata=["not", "an", "object"])
        )
        self.assertEqual(task.metadata, ["not", "an", "object"])
        with self.assertRaises(TypeError):
            self.registry.record_checkpoint(
                "task-001", "cp-invalid", TS_NEXT, "IN_PROGRESS"
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
