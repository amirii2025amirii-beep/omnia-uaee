from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from omnia_dev_engine.trust_core_v1.universal_data_model import Agent, _require_non_empty, _require_timestamp


@dataclass(frozen=True)
class AgentVersionRecord:
    agent_id: str
    version_tag: str
    recorded_at: str
    model: str
    model_version: str
    permissions: tuple[str, ...]
    delegation_scope: str
    status: str
    notes: str = ""

    def __post_init__(self) -> None:
        _require_non_empty(self.agent_id, "agent_id")
        _require_non_empty(self.version_tag, "version_tag")
        _require_timestamp(self.recorded_at, "recorded_at")
        _require_non_empty(self.model, "model")
        _require_non_empty(self.model_version, "model_version")


@dataclass
class AgentIdentityRegistry:
    """In-memory additive registry for agent identities, scopes, and version history."""

    _agents: dict[str, Agent] = field(default_factory=dict)
    _history: dict[str, list[AgentVersionRecord]] = field(default_factory=dict)

    def register_agent(self, agent: Agent, version_tag: str = "v1", notes: str = "INITIAL_REGISTRATION") -> Agent:
        if agent.agent_id in self._agents:
            raise ValueError(f"Agent already registered: {agent.agent_id}")
        self._agents[agent.agent_id] = agent
        self._history[agent.agent_id] = [
            AgentVersionRecord(
                agent_id=agent.agent_id,
                version_tag=version_tag,
                recorded_at=agent.created_at,
                model=agent.model,
                model_version=agent.model_version,
                permissions=agent.permissions,
                delegation_scope=agent.delegation_scope,
                status=agent.status,
                notes=notes,
            )
        ]
        return agent

    def update_agent_policy_or_status(
        self,
        agent_id: str,
        updated_at: str,
        permissions: tuple[str, ...] | None = None,
        delegation_scope: str | None = None,
        status: str | None = None,
        version_tag: str | None = None,
        notes: str = "POLICY_OR_STATUS_UPDATE",
    ) -> Agent:
        _require_non_empty(agent_id, "agent_id")
        _require_timestamp(updated_at, "updated_at")
        if agent_id not in self._agents:
            raise KeyError(f"Unknown agent_id: {agent_id}")
        current = self._agents[agent_id]
        next_agent = Agent(
            agent_id=current.agent_id,
            agent_name=current.agent_name,
            provider=current.provider,
            model=current.model,
            model_version=current.model_version,
            created_at=current.created_at,
            schema_version=current.schema_version,
            capabilities=current.capabilities,
            permissions=permissions if permissions is not None else current.permissions,
            delegation_scope=delegation_scope if delegation_scope is not None else current.delegation_scope,
            status=status if status is not None else current.status,
            metadata={**current.metadata, "last_updated_at": updated_at},
        )
        self._agents[agent_id] = next_agent
        hist = self._history.setdefault(agent_id, [])
        tag = version_tag or f"v{len(hist) + 1}"
        hist.append(
            AgentVersionRecord(
                agent_id=next_agent.agent_id,
                version_tag=tag,
                recorded_at=updated_at,
                model=next_agent.model,
                model_version=next_agent.model_version,
                permissions=next_agent.permissions,
                delegation_scope=next_agent.delegation_scope,
                status=next_agent.status,
                notes=notes,
            )
        )
        return next_agent

    def get_agent(self, agent_id: str) -> Agent:
        if agent_id not in self._agents:
            raise KeyError(f"Unknown agent_id: {agent_id}")
        return self._agents[agent_id]

    def history(self, agent_id: str) -> tuple[AgentVersionRecord, ...]:
        if agent_id not in self._history:
            raise KeyError(f"Unknown agent_id: {agent_id}")
        return tuple(self._history[agent_id])

    def list_agents(self) -> tuple[Agent, ...]:
        return tuple(self._agents.values())
