import unittest

from omnia_dev_engine.trust_core_v1.mcp_governance_bridge import GovernedMCPBridge
from omnia_dev_engine.trust_core_v1.mcp_tool_registry import MCPToolRegistry, MCPToolSpec
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY = b"mcp-bridge-test-key-0000000000000000"[:32]
TS = "2026-01-01T00:00:00+00:00"


def _setup(risk_level="LOW", with_rule=True):
    rt = GovernedRuntime(signing_key=KEY)
    if with_rule:
        rt.add_rule(PolicyRule(
            rule_id="ALLOW-MCP-FILES", action_type="MCP_TOOL:FILES", risk_level=risk_level,
            verdict="ALLOW", allowed_scopes=(), description="allow file tools",
        ))
    registry = MCPToolRegistry(auth_gate=rt.auth_gate)
    registry.register_tool(MCPToolSpec(
        tool_id="tool-read-file", name="read_file", category="FILES",
        required_scope="files:read", risk_level=risk_level,
        registered_at=TS, endpoint_or_uri="mcp://fs/read",
    ))
    return GovernedMCPBridge(runtime=rt, registry=registry), rt


class TestGovernedMCPBridge(unittest.TestCase):
    def test_allowed_invocation_recorded_end_to_end(self):
        bridge, rt = _setup()
        inv = bridge.invoke(
            execution_id="mcp-1", agent_id="agent-1", tool_id="tool-read-file",
            arguments={"path": "a.txt"},
        )
        self.assertEqual(inv.status, "ALLOWED_RECORDED")
        self.assertIsNotNone(inv.output_digest)
        audit = rt.audit()
        self.assertEqual(audit["receipt_count"], 1)
        self.assertTrue(audit["chain_valid"])
        self.assertTrue(audit["signatures_valid"])
        rt.close()

    def test_denied_by_default_deny_policy(self):
        bridge, rt = _setup(risk_level="CRITICAL", with_rule=False)
        inv = bridge.invoke(
            execution_id="mcp-2", agent_id="agent-1", tool_id="tool-read-file",
            arguments={"path": "a.txt"},
        )
        self.assertEqual(inv.status, "DENIED_BLOCKED")
        self.assertTrue(inv.error_note.startswith("BLOCKED_BY_GATE:DENIED"))
        self.assertEqual(rt.audit()["receipt_count"], 1)
        rt.close()

    def test_every_invocation_lands_in_signed_ledger(self):
        bridge, rt = _setup()
        bridge.invoke(execution_id="mcp-3", agent_id="agent-1", tool_id="tool-read-file", arguments={"i": 1})
        bridge.invoke(execution_id="mcp-4", agent_id="agent-1", tool_id="tool-read-file", arguments={"i": 2})
        recs = rt.receipts()
        self.assertEqual(len(recs), 2)
        self.assertTrue(rt.audit()["chain_valid"])
        self.assertEqual(len(bridge.invocations()), 2)
        rt.close()


if __name__ == "__main__":
    unittest.main()
