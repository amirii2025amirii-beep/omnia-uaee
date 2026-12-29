# DEPRECATED (OMNIA queue step 055, Phase 94M Phase 2, 2026-12-29):
# jarvis-legacy tree test - kept as-is per docs/OMNIA_LEGACY_TREE_DISPOSITION_20261229.md.
# Gradual merge into omnia_dev_engine is planned (queue step 056). Do NOT extend this file.
import tempfile
import unittest
from pathlib import Path

from jarvis.trust.agent_identity_registry_v1 import (
    AgentIdentityRegistry,
    DuplicateAgentError,
    RegistryError,
)


class AgentIdentityRegistryTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "trust_test.db"
        self.registry = AgentIdentityRegistry(self.db_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def register(self, agent_id="agent-001", **kwargs):
        defaults = {
            "agent_id": agent_id,
            "agent_name": "Test Agent",
            "agent_type": "LOCAL",
            "runtime_environment": "TERMUX",
            "delegation_scope": ["research", "analysis"],
        }
        defaults.update(kwargs)
        return self.registry.register_agent(**defaults)

    def test_valid_registration(self):
        agent = self.register()
        self.assertEqual(agent["agent_id"], "agent-001")
        self.assertEqual(agent["status"], "ACTIVE")

    def test_duplicate_identity_rejected(self):
        self.register()
        with self.assertRaises(DuplicateAgentError):
            self.register()

    def test_invalid_identifier_rejected(self):
        with self.assertRaises(RegistryError):
            self.register(agent_id=" invalid ")

    def test_agent_retrieval(self):
        self.register()
        agent = self.registry.get_agent("agent-001")
        self.assertEqual(agent["agent_name"], "Test Agent")

    def test_agent_listing(self):
        self.register("agent-001")
        self.register("agent-002")
        self.assertEqual(len(self.registry.list_agents()), 2)

    def test_default_deny(self):
        self.register()
        self.assertEqual(
            self.registry.check_permission(
                "agent-001", "workspace.write"
            ),
            "DENY",
        )

    def test_explicit_permission_decision(self):
        self.register()
        self.registry.set_permission(
            "agent-001", "workspace.read", "ALLOW"
        )
        self.assertEqual(
            self.registry.check_permission(
                "agent-001", "workspace.read"
            ),
            "ALLOW",
        )

    def test_capability_registration_and_assignment(self):
        self.registry.register_capability(
            "research", "1.0", "Research capability"
        )
        agent = self.register(capabilities=["research"])
        self.assertEqual(
            agent["capabilities"][0]["capability_id"],
            "research",
        )

    def test_unknown_capability_rejected(self):
        with self.assertRaises(RegistryError):
            self.register(capabilities=["unknown-capability"])

    def test_delegation_within_parent_scope(self):
        self.register(
            "parent",
            delegation_scope=["research", "analysis"],
        )
        self.register("child", delegation_scope=["research"])

        result = self.registry.delegate(
            delegation_id="delegation-001",
            parent_agent_id="parent",
            delegated_agent_id="child",
            delegation_scope=["research"],
        )
        self.assertEqual(result["delegation_status"], "ACTIVE")

    def test_delegation_outside_parent_scope_rejected(self):
        self.register("parent", delegation_scope=["research"])
        self.register("child")

        with self.assertRaises(RegistryError):
            self.registry.delegate(
                delegation_id="delegation-002",
                parent_agent_id="parent",
                delegated_agent_id="child",
                delegation_scope=["shell.execute"],
            )

    def test_history_preserved(self):
        self.register()
        self.registry.update_agent(
            "agent-001", agent_name="Updated Agent"
        )
        history = self.registry.get_history("agent-001")
        event_types = [event["event_type"] for event in history]

        self.assertIn("AGENT_REGISTERED", event_types)
        self.assertIn("AGENT_UPDATED", event_types)

    def test_deactivation(self):
        self.register()
        self.registry.deactivate_agent("agent-001")

        self.assertEqual(
            self.registry.get_agent("agent-001")["status"],
            "INACTIVE",
        )
        self.assertEqual(
            self.registry.check_permission(
                "agent-001", "workspace.read"
            ),
            "DENY",
        )

    def test_persistence_across_instances(self):
        self.register()

        second_registry = AgentIdentityRegistry(self.db_path)
        agent = second_registry.get_agent("agent-001")

        self.assertEqual(agent["agent_id"], "agent-001")

    def test_missing_agent_rejected(self):
        with self.assertRaises(RegistryError):
            self.registry.get_agent("missing-agent")


if __name__ == "__main__":
    unittest.main(verbosity=2)
