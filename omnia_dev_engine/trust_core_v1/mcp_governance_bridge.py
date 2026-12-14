from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from omnia_dev_engine.trust_core_v1.mcp_tool_registry import MCPInvocationRecord, MCPToolRegistry
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

MCP_EXECUTOR_KIND = "MCP_CALL"


@dataclass
class GovernedMCPBridge:
    """Routes all MCP tool invocations through GovernedRuntime; registry is catalog-only."""

    runtime: GovernedRuntime
    registry: MCPToolRegistry
    _records: list[MCPInvocationRecord] = field(default_factory=list)

    def __post_init__(self) -> None:
        try:
            self.runtime.register_executor(MCP_EXECUTOR_KIND, self._default_handler)
        except ValueError:
            pass

    @staticmethod
    def _default_handler(arguments: dict[str, Any]) -> dict[str, Any]:
        return {"status": "MCP_RECORDED_NO_LIVE_EXEC", "args_digest_present": bool(arguments)}

    def invoke(
        self,
        *,
        execution_id: str,
        agent_id: str,
        tool_id: str,
        arguments: dict[str, Any],
    ) -> MCPInvocationRecord:
        tool = self.registry.get_tool(tool_id)
        rec = self.runtime.execute(
            execution_id=execution_id,
            subject_id=agent_id,
            action_type=f"MCP_TOOL:{tool.category}",
            scope=tool.required_scope,
            risk_level=tool.risk_level,
            executor_kind=MCP_EXECUTOR_KIND,
            arguments=arguments,
        )
        if rec.status == "EXECUTED":
            inv = MCPInvocationRecord(
                invocation_id=execution_id,
                tool_id=tool_id,
                agent_id=agent_id,
                recorded_at=rec.requested_at,
                authorization_id=rec.authorization_id,
                status="ALLOWED_RECORDED",
                input_digest=rec.input_digest,
                output_digest=rec.output_digest,
                error_note=None,
            )
        else:
            inv = MCPInvocationRecord(
                invocation_id=execution_id,
                tool_id=tool_id,
                agent_id=agent_id,
                recorded_at=rec.requested_at,
                authorization_id=rec.authorization_id,
                status="DENIED_BLOCKED",
                input_digest=rec.input_digest,
                output_digest=None,
                error_note=rec.error_note,
            )
        self._records.append(inv)
        return inv

    def invocations(self) -> tuple[MCPInvocationRecord, ...]:
        return tuple(self._records)
