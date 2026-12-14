from __future__ import annotations

import unittest

from omnia_dev_engine.trust_core_v1.action_registry import ActionRegistry
from omnia_dev_engine.trust_core_v1.source_registry import SourceRegistry
from omnia_dev_engine.trust_core_v1.universal_data_model import Action, Source


class Phase4AndPhase5RegistryTests(unittest.TestCase):
    def test_action_registration_and_status_history(self) -> None:
        ts = "2026-12-09T18:30:00Z"
        actions = ActionRegistry()
        act = Action("ac-1", "tk-1", "ag-1", "INSPECT_SPEC", ts, input_digest="0" * 64)
        actions.register_action(act)
        self.assertEqual(actions.get_action("ac-1").execution_status, "NOT_EXECUTED")

        updated = actions.record_transition(
            "ac-1",
            recorded_at="2026-12-09T18:31:00Z",
            execution_status="PREPARED",
            authorization_id="auth-pending-1",
            note="PREPARED_FOR_POLICY_CHECK",
        )
        self.assertEqual(updated.execution_status, "PREPARED")
        self.assertEqual(updated.authorization_id, "auth-pending-1")
        self.assertEqual(len(actions.history("ac-1")), 2)
        self.assertEqual(len(actions.by_task("tk-1")), 1)

    def test_source_registration_digest_lookup_and_revisions(self) -> None:
        ts = "2026-12-09T18:35:00Z"
        sources = SourceRegistry()
        src = Source("src-1", "DOCUMENT", "spec://trust-core-v1", ts, "a" * 64)
        sources.register_source(src)
        self.assertEqual(len(sources.find_by_digest("a" * 64)), 1)

        rev = sources.record_revision(
            "src-1",
            version="2",
            recorded_at="2026-12-09T18:40:00Z",
            content_hash="b" * 64,
            status="STALE_PREVIOUS_DIGEST",
        )
        self.assertEqual(rev.version, "2")
        self.assertEqual(len(sources.history("src-1")), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
