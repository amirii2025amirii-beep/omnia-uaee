from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from omnia_dev_engine.trust_core_v1.authorization_gate import AuthorizationGate
from omnia_dev_engine.trust_core_v1.universal_data_model import (
    _require_non_empty,
    _require_timestamp,
    canonical_digest,
)

ALLOWED_MCP_CATEGORIES: tuple[str, ...] = (
    "FILES",
    "WEB",
    "GIT",
    "DATABASE",
    "SEARCH",
    "EXTERNAL_API",
    "CUSTOM",
)


@dataclass(frozen=True)
class MCPToolSpec:
    tool_id: str
    name: str
    category: str
    required_scope: str
    risk_level: str
    registered_at: str
    endpoint_or_uri: str
    description: str = ""

    def __post_init__(self) -> None:
        _require_non_empty(self.tool_id, "tool_id")
        _require_non_empty(self.name, "name")
        cat = self.category.strip().upper()
        if cat not in ALLOWED_MCP_CATEGORIES:
            raise ValueError(f"Unsupported MCP tool category: {self.category}")
        object.__setattr__(self, "category", cat)
        _require_non_empty(self.required_scope, "required_scope")
        _require_non_empty(self.risk_level, "risk_level")
        _require_timestamp(self.registered_at, "registered_at")
        _require_non_empty(self.endpoint_or_uri, "endpoint_or_uri")


@dataclass(frozen=True)
class MCPInvocationRecord:
    invocation_id: str
    tool_id: str
    agent_id: str
    recorded_at: str
    authorization_id: str
    status: str  # ALLOWED_RECORDED | DENIED_BLOCKED
    input_digest: str
    output_digest: str | None = None
    error_note: str | None = None
    record_hash: str = field(init=False)

    def __post_init__(self) -> None:
        _require_non_empty(self.invocation_id, "invocation_id")
        _require_non_empty(self.tool_id, "tool_id")
        _require_non_empty(self.agent_id, "agent_id")
        _require_timestamp(self.recorded_at, "recorded_at")
        _require_non_empty(self.authorization_id, "authorization_id")
        _require_non_empty(self.status, "status")
        _require_non_empty(self.input_digest, "input_digest")
        payload = {
            "invocation_id": self.invocation_id,
            "tool_id": self.tool_id,
            "agent_id": self.agent_id,
            "recorded_at": self.recorded_at,
            "authorization_id": self.authorization_id,
            "status": self.status,
            "input_digest": self.input_digest,
            "output_digest": self.output_digest,
            "error_note": self.error_note,
        }
        object.__setattr__(self, "record_hash", canonical_digest(payload))


@dataclass
class MCPToolRegistry:
    """Standardized MCP tool registry enforcing AuthorizationGate before recording tool invocations."""

    auth_gate: AuthorizationGate
    _tools: dict[str, MCPToolSpec] = field(default_factory=dict)
    _invocations: list[MCPInvocationRecord] = field(default_factory=list)

    def register_tool(self, spec: MCPToolSpec) -> MCPToolSpec:
        if spec.tool_id in self._tools:
            raise ValueError(f"Duplicate MCP tool_id: {spec.tool_id}")
        self._tools[spec.tool_id] = spec
        return spec

    def get_tool(self, tool_id: str) -> MCPToolSpec:
        if tool_id not in self._tools:
            raise KeyError(f"Unknown MCP tool_id: {tool_id}")
        return self._tools[tool_id]

    def list_tools(self, category: str | None = None) -> tuple[MCPToolSpec, ...]:
        if category is None:
            return tuple(self._tools.values())
        cat = category.strip().upper()
        return tuple(t for t in self._tools.values() if t.category == cat)

    def invoke_with_gate(
        self,
        invocation_id: str,
        tool_id: str,
        agent_id: str,
        recorded_at: str,
        arguments: dict[str, Any],
        simulated_output: dict[str, Any] | None = None,
    ) -> MCPInvocationRecord:
        tool = self.get_tool(tool_id)
        input_hash = canonical_digest(arguments)
        auth = self.auth_gate.request_authorization(
            authorization_id=f"auth-{invocation_id}",
            action_id=f"mcp-{invocation_id}",
            subject_id=agent_id,
            action_type=f"MCP_TOOL:{tool.category}",
            scope=tool.required_scope,
            risk_level=tool.risk_level,
            requested_at=recorded_at,
        )

        if not self.auth_gate.can_execute(auth.authorization_id):
            rec = MCPInvocationRecord(
                invocation_id=invocation_id,
                tool_id=tool.tool_id,
                agent_id=agent_id,
                recorded_at=recorded_at,
                authorization_id=auth.authorization_id,
                status="DENIED_BLOCKED",
                input_digest=input_hash,
                output_digest=None,
                error_note=f"BLOCKED_BY_GATE:{auth.decision}",
            )
            self._invocations.append(rec)
            return rec

        out_hash = canonical_digest(simulated_output if simulated_output is not None else {"status": "RECORDED_NO_LIVE_EXEC"})
        rec = MCPInvocationRecord(
            invocation_id=invocation_id,
            tool_id=tool.tool_id,
            agent_id=agent_id,
            recorded_at=recorded_at,
            authorization_id=auth.authorization_id,
            status="ALLOWED_RECORDED",
            input_digest=input_hash,
            output_digest=out_hash,
            error_note=None,
        )
        self._invocations.append(rec)
        return rec

    def invocations(self) -> tuple[MCPInvocationRecord, ...]:
        return tuple(self._invocations)
