# DEPRECATED (OMNIA queue step 055, Phase 94M Phase 2, 2026-12-29):
# jarvis-legacy tree test - kept as-is per docs/OMNIA_LEGACY_TREE_DISPOSITION_20261229.md.
# Gradual merge into omnia_dev_engine is planned (queue step 056). Do NOT extend this file.
import tempfile
import unittest
from pathlib import Path
from jarvis.core.audit import AuditLog
from jarvis.agents.registry import AgentRegistry
from jarvis.agents.workflow import MultiAgentWorkflow

class AgentTests(unittest.TestCase):
    def test_registry_allowlist(self):
        registry = AgentRegistry()
        self.assertEqual({a.agent_id for a in registry.list_agents()},
                         {"research", "analyst", "verifier"})
        with self.assertRaises(KeyError):
            registry.get("untrusted-agent")

    def test_workflow_order_and_status(self):
        with tempfile.TemporaryDirectory() as td:
            audit = AuditLog(Path(td) / "audit.jsonl")
            result = MultiAgentWorkflow(audit).run("Review a software security claim")
            self.assertEqual(result["status"], "COMPLETED")
            self.assertEqual([x["agent_id"] for x in result["agents"]],
                             ["research", "analyst", "verifier"])
            self.assertTrue(all(x["status"] == "COMPLETED" for x in result["agents"]))
            self.assertEqual(result["runtime"], "deterministic_local_demo")

    def test_empty_objective_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            runtime = MultiAgentWorkflow(AuditLog(Path(td) / "audit.jsonl")).runtime
            with self.assertRaises(ValueError):
                runtime.run("research", " ")

if __name__ == "__main__":
    unittest.main()
