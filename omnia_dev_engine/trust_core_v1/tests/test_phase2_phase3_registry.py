from __future__ import annotations

import unittest

from omnia_dev_engine.trust_core_v1.agent_identity import AgentIdentityRegistry
from omnia_dev_engine.trust_core_v1.task_registry import TaskRegistry
from omnia_dev_engine.trust_core_v1.universal_data_model import Agent, Task


class Phase2AndPhase3RegistryTests(unittest.TestCase):
    def test_agent_registration_scope_and_version_history(self) -> None:
        ts = "2026-12-09T18:10:00Z"
        reg = AgentIdentityRegistry()
        ag = Agent(
            agent_id="ag-research-1",
            agent_name="Researcher",
            provider="local-mesh",
            model="qwen-coder",
            model_version="1.0",
            created_at=ts,
            permissions=("READ_SOURCE",),
            delegation_scope="SCOPED_TASK_ONLY",
        )
        reg.register_agent(ag, version_tag="v1.0")
        updated = reg.update_agent_policy_or_status(
            "ag-research-1",
            updated_at="2026-12-09T18:15:00Z",
            permissions=("READ_SOURCE", "PROPOSE_CLAIM"),
            status="ACTIVE",
            notes="EXPANDED_READ_AND_CLAIM_PROPOSAL",
        )
        self.assertEqual(updated.permissions, ("READ_SOURCE", "PROPOSE_CLAIM"))
        self.assertEqual(len(reg.history("ag-research-1")), 2)

    def test_task_hierarchy_assignment_and_checkpoints(self) -> None:
        ts = "2026-12-09T18:20:00Z"
        tasks = TaskRegistry()
        parent = tasks.create_task(Task("tk-root", "Audit Trust Core v1", ts))
        child = tasks.create_task(Task("tk-sub-1", "Check schema fields", ts, parent_task_id=parent.task_id))
        tasks.assign_agent(child.task_id, "ag-research-1", "2026-12-09T18:21:00Z")
        tasks.record_checkpoint(
            child.task_id,
            checkpoint_id="cp-1",
            recorded_at="2026-12-09T18:22:00Z",
            status="CHECKPOINTED",
            progress_note="SCHEMA_CHECKED",
            artifact_ref="ckpt://sub-1-cp1",
        )
        self.assertEqual(tasks.subtasks(parent.task_id), (tasks.get_task(child.task_id),))
        self.assertEqual(tasks.get_task(child.task_id).status, "CHECKPOINTED")
        self.assertEqual(len(tasks.checkpoints(child.task_id)), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
