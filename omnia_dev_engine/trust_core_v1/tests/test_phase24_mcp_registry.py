from __future__ import annotations

import unittest

from omnia_dev_engine.trust_core_v1.authorization_gate import AuthorizationGate
from omnia_dev_engine.trust_core_v1.mcp_tool_registry import MCPToolRegistry, MCPToolSpec
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyEngine, PolicyRule


class Phase24MCPToolRegistryTests(unittest.TestCase):
    def test_mcp_registration_default_deny_and_authorized_invocation(self) -> None:
        ts = "2026-12-09T21:20:00Z"
        pol = PolicyEngine()
        pol.add_rule(PolicyRule("r-git", "MCP_TOOL:GIT", "LOW", "ALLOW", allowed_scopes=("REPO_READ",)))
        gate = AuthorizationGate(pol)
        mcp = MCPToolRegistry(gate)

        mcp.register_tool(MCPToolSpec("mcp-git", "git_status", "GIT", "REPO_READ", "LOW", ts, "mcp://git"))
        mcp.register_tool(MCPToolSpec("mcp-db", "sql_exec", "DATABASE", "DB_WRITE", "HIGH", ts, "mcp://db"))

        blocked = mcp.invoke_with_gate("inv-1", "mcp-db", "ag-1", ts, {"query": "SELECT 1"})
        self.assertEqual(blocked.status, "DENIED_BLOCKED")
        self.assertIsNone(blocked.output_digest)

        allowed = mcp.invoke_with_gate("inv-2", "mcp-git", "ag-1", ts, {"repo": "omnia"}, {"clean": True})
        self.assertEqual(allowed.status, "ALLOWED_RECORDED")
        self.assertIsNotNone(allowed.output_digest)
        self.assertEqual(len(mcp.invocations()), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
