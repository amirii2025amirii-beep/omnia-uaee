# DEPRECATED (OMNIA queue step 055, Phase 94M Phase 2, 2026-12-29):
# jarvis-legacy tree test - kept as-is per docs/OMNIA_LEGACY_TREE_DISPOSITION_20261229.md.
# Gradual merge into omnia_dev_engine is planned (queue step 056). Do NOT extend this file.
import tempfile
import unittest
from pathlib import Path

from jarvis.trust.action_registry_v1 import (
    ActionRegistry,
    ActionRegistryError,
    DuplicateActionError,
    ActionNotFoundError,
    InvalidActionTransition,
)


class ActionRegistryTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "actions.db"
        self.registry = ActionRegistry(self.db)

    def tearDown(self):
        self.temp.cleanup()

    def register(self, action_id="action-001", **kwargs):
        values = {
            "action_id": action_id,
            "task_id": "task-001",
            "requesting_agent_id": "agent-001",
            "requested_operation": "workspace.read",
        }
        values.update(kwargs)
        return self.registry.register_action(**values)

    def test_registration(self):
        action = self.register()
        self.assertEqual(
            action["execution_status"], "NOT_STARTED"
        )

    def test_duplicate_action_rejected(self):
        self.register()
        with self.assertRaises(DuplicateActionError):
            self.register()

    def test_retrieval(self):
        self.register()
        self.assertEqual(
            self.registry.get_action(
                "action-001"
            )["requested_operation"],
            "workspace.read",
        )

    def test_listing(self):
        self.register("action-001")
        self.register("action-002")
        self.assertEqual(
            len(self.registry.list_actions()), 2
        )

    def test_task_filter(self):
        self.register("action-001", task_id="task-001")
        self.register("action-002", task_id="task-002")
        self.assertEqual(
            len(self.registry.list_actions(task_id="task-001")),
            1,
        )

    def test_metadata_registration(self):
        action = self.register(
            metadata={"scope": "read-only"}
        )
        self.assertEqual(
            action["metadata"]["scope"], "read-only"
        )

    def test_metadata_update(self):
        self.register()
        action = self.registry.update_metadata(
            "action-001",
            {"version": 2},
        )
        self.assertEqual(action["metadata"]["version"], 2)

    def test_invalid_metadata_rejected(self):
        with self.assertRaises(ActionRegistryError):
            self.register(metadata=["invalid"])

    def test_invalid_execution_status_rejected(self):
        with self.assertRaises(ActionRegistryError):
            self.register(execution_status="AUTHORIZED")

    def test_valid_execution_transition(self):
        self.register()
        result = self.registry.record_execution_status(
            "action-001", "RUNNING"
        )
        self.assertEqual(
            result["execution_status"], "RUNNING"
        )

    def test_invalid_execution_transition_rejected(self):
        self.register()
        with self.assertRaises(InvalidActionTransition):
            self.registry.record_execution_status(
                "action-001", "SUCCEEDED"
            )

    def test_unknown_status_preserved(self):
        self.register(execution_status="UNKNOWN")
        self.assertEqual(
            self.registry.get_action(
                "action-001"
            )["execution_status"],
            "UNKNOWN",
        )
        with self.assertRaises(InvalidActionTransition):
            self.registry.record_execution_status(
                "action-001", "RUNNING"
            )

    def test_event_history(self):
        self.register()
        self.registry.record_execution_status(
            "action-001", "RUNNING"
        )
        history = self.registry.get_history("action-001")
        types = [item["event_type"] for item in history]
        self.assertIn("ACTION_REGISTERED", types)
        self.assertIn("EXECUTION_STATUS_RECORDED", types)

    def test_persistence(self):
        self.register()
        second = ActionRegistry(self.db)
        self.assertEqual(
            second.get_action("action-001")["action_id"],
            "action-001",
        )

    def test_missing_action_rejected(self):
        with self.assertRaises(ActionNotFoundError):
            self.registry.get_action("missing")

    def test_terminal_status_cannot_restart(self):
        self.register()
        self.registry.record_execution_status(
            "action-001", "RUNNING"
        )
        self.registry.record_execution_status(
            "action-001", "SUCCEEDED"
        )
        with self.assertRaises(InvalidActionTransition):
            self.registry.record_execution_status(
                "action-001", "RUNNING"
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
