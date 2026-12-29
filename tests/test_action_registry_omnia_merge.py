"""Queue step 056: Phase 94M Phase 3 - legacy merge pilot (action registry).

First GRADUAL MERGE of a jarvis-legacy test file into the omnia_dev_engine
suite, per docs/OMNIA_LEGACY_MERGE_PLAN_20261229.md. The legacy file
tests/test_action_registry_v1.py stays in place (disposition: nothing is
deleted until the port is proven). This file re-expresses the legacy test
intent against the omnia API, and pins the semantic gaps that have NO
omnia equivalent (SQLite persistence, update_metadata, legacy transition
state machine) as an explicit, failing-if-regressed contract - recorded
evidence, not silent omission.
"""
from __future__ import annotations

import unittest

from omnia_dev_engine.trust_core_v1.action_registry import ActionRegistry
from omnia_dev_engine.trust_core_v1.universal_data_model import Action

TS = "2026-12-29T00:00:00+00:00"


def _action(action_id="action-001", task_id="task-001", **kw):
    values = dict(
        action_id=action_id,
        task_id=task_id,
        agent_id="agent-001",
        action_type="workspace.read",
        created_at=TS,
    )
    values.update(kw)
    return Action(**values)


class ActionRegistryOmniaMergeTests(unittest.TestCase):
    """Legacy test_action_registry_v1.py intent, re-expressed for omnia."""

    def setUp(self):
        self.registry = ActionRegistry()

    def test_registration_seeds_history_with_initial_state(self):
        action = self.registry.register_action(_action())
        self.assertEqual(action.execution_status, "NOT_EXECUTED")
        history = self.registry.history("action-001")
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0].execution_status, "NOT_EXECUTED")
        self.assertEqual(history[0].note, "ACTION_RECORDED")

    def test_duplicate_registration_rejected(self):
        self.registry.register_action(_action())
        with self.assertRaises(ValueError):
            self.registry.register_action(_action())

    def test_retrieval_returns_registered_fields(self):
        self.registry.register_action(_action())
        action = self.registry.get_action("action-001")
        self.assertEqual(action.task_id, "task-001")
        self.assertEqual(action.agent_id, "agent-001")
        self.assertEqual(action.action_type, "workspace.read")

    def test_task_filter_via_by_task(self):
        self.registry.register_action(_action("action-001", task_id="task-001"))
        self.registry.register_action(_action("action-002", task_id="task-002"))
        self.assertEqual(len(self.registry.by_task("task-001")), 1)
        self.assertEqual(
            self.registry.by_task("task-001")[0].action_id, "action-001"
        )

    def test_valid_transition_updates_state_and_history(self):
        self.registry.register_action(_action())
        updated = self.registry.record_transition(
            "action-001", TS, "IN_FLIGHT", authorization_id="auth-1"
        )
        self.assertEqual(updated.execution_status, "IN_FLIGHT")
        self.assertEqual(updated.authorization_id, "auth-1")
        self.assertIn("last_transition_at", updated.metadata)
        history = self.registry.history("action-001")
        self.assertEqual(
            [r.execution_status for r in history],
            ["NOT_EXECUTED", "IN_FLIGHT"],
        )

    def test_invalid_status_rejected_everywhere(self):
        with self.assertRaises(ValueError):
            self.registry.register_action(
                _action(execution_status="AUTHORIZED")
            )
        self.registry.register_action(_action())
        with self.assertRaises(ValueError):
            self.registry.record_transition("action-001", TS, "SUCCEEDED")

    def test_unknown_action_rejected(self):
        with self.assertRaises(KeyError):
            self.registry.get_action("missing")
        with self.assertRaises(KeyError):
            self.registry.record_transition("missing", TS, "IN_FLIGHT")
        with self.assertRaises(KeyError):
            self.registry.history("missing")

    def test_semantic_gaps_are_explicit_not_silent(self):
        # Honest boundary: legacy-only behaviors with NO omnia equivalent
        # (SQLite persistence, update_metadata, terminal-transition guard)
        # are pinned here as a failing-if-regressed contract. The omnia
        # registry must stay in-memory and rule-free UNTIL the merge plan
        # decides otherwise - these assertions record today's gap, they
        # do not celebrate it.
        self.assertFalse(hasattr(self.registry, "update_metadata"))
        self.registry.register_action(_action())
        # the legacy guard would reject SUCCEEDED -> RUNNING; omnia (today) does not
        self.registry.record_transition("action-001", TS, "COMPLETED")
        back = self.registry.record_transition("action-001", TS, "IN_FLIGHT")
        self.assertEqual(back.execution_status, "IN_FLIGHT")


if __name__ == "__main__":
    unittest.main(verbosity=2)
