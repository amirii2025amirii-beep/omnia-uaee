import tempfile
import unittest
from pathlib import Path

from omnia_dev_engine.trust_core_v1.agent_registry import (
    AgentProfile,
    AgentRegistryStore,
    GovernedAgentRegistry,
)
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY = b"agent-registry-test-key-0000000000000"[:32]
FIXED_TS = "2026-01-01T00:00:00+00:00"


def profile(agent_id: str = "agent-1", role: str = "WORKER", capabilities: tuple[str, ...] = ("run",)) -> AgentProfile:
    return AgentProfile(agent_id=agent_id, role=role, created_at=FIXED_TS, capabilities=capabilities)


class TestAgentProfile(unittest.TestCase):
    def test_rejects_bad_role(self) -> None:
        with self.assertRaises(ValueError):
            profile(role="SUPERUSER")

    def test_rejects_empty_id(self) -> None:
        with self.assertRaises(ValueError):
            profile(agent_id="  ")


class TestGovernedAgentRegistry(unittest.TestCase):
    def _setup(self, d: str, allow: bool = True):
        rt = GovernedRuntime(signing_key=KEY)
        store = AgentRegistryStore(Path(d) / "agents.jsonl")
        registry = GovernedAgentRegistry(rt, store)
        if allow:
            registry.allow_registration()
        return rt, registry, store

    def test_register_executes_with_signed_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, registry, store = self._setup(d)
            result = registry.register(execution_id="ag-1", profile=profile())
            self.assertEqual(result["status"], "EXECUTED")
            self.assertTrue(registry.has("agent-1"))
            self.assertEqual(result["stored"]["receipt_digest"], result["receipt"].output_digest)
            self.assertTrue(registry.verify_chain())
            rt.close()

    def test_default_deny_blocks_registration(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, registry, store = self._setup(d, allow=False)
            result = registry.register(execution_id="ag-2", profile=profile())
            self.assertEqual(result["status"], "BLOCKED_BY_GATE")
            self.assertEqual(store.count(), 0)
            rt.close()

    def test_duplicate_agent_id_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, registry, store = self._setup(d)
            registry.register(execution_id="ag-3", profile=profile())
            with self.assertRaises(ValueError) as ctx:
                registry.register(execution_id="ag-4", profile=profile(role="PLANNER"))
            self.assertIn("DUPLICATE_AGENT_ID", str(ctx.exception))
            self.assertEqual(store.count(), 1)
            rt.close()

    def test_list_filters_by_role(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, registry, store = self._setup(d)
            registry.register(execution_id="ag-5", profile=profile("agent-1", "WORKER"))
            registry.register(execution_id="ag-6", profile=profile("agent-2", "PLANNER"))
            registry.register(execution_id="ag-7", profile=profile("agent-3", "PLANNER"))
            self.assertEqual(registry.count(), 3)
            self.assertEqual(len(registry.list("PLANNER")), 2)
            self.assertEqual(len(registry.list("WORKER")), 1)
            rt.close()

    def test_replay_blocked_without_store_growth(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, registry, store = self._setup(d)
            registry.register(execution_id="ag-8", profile=profile())
            result = registry.register(execution_id="ag-8", profile=profile("agent-2"))
            self.assertEqual(result["status"], "BLOCKED_BY_GATE")
            self.assertIn("DUPLICATE_EXECUTION_ID", result["error_note"])
            self.assertEqual(store.count(), 1)
            rt.close()

    def test_persistence_and_tamper_detection(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, registry, store = self._setup(d)
            registry.register(execution_id="ag-9", profile=profile("agent-1", "WORKER"))
            registry.register(execution_id="ag-10", profile=profile("agent-2", "PLANNER"))
            rt.close()
            path = Path(d) / "agents.jsonl"
            reloaded = AgentRegistryStore(path)
            self.assertEqual(reloaded.count(), 2)
            self.assertTrue(reloaded.verify_chain())
            lines = path.read_text(encoding="utf-8").splitlines()
            tampered = lines[0].replace('"WORKER"', '"PLANNER"')
            path.write_text("\n".join([tampered] + lines[1:]) + "\n", encoding="utf-8")
            self.assertFalse(AgentRegistryStore(path).verify_chain())

    def test_get_returns_profile(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, registry, store = self._setup(d)
            registry.register(execution_id="ag-11", profile=profile("agent-1", "AUDITOR", ("audit",)))
            stored = registry.get("agent-1")
            self.assertEqual(stored["agent"]["role"], "AUDITOR")
            self.assertEqual(stored["agent"]["capabilities"], ["audit"])
            rt.close()


if __name__ == "__main__":
    unittest.main()
