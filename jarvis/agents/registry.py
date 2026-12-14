from dataclasses import dataclass
from typing import Callable

@dataclass(frozen=True)
class AgentSpec:
    agent_id: str
    role: str
    description: str

class AgentRegistry:
    """Explicit allow-listed agent registry; no dynamic code loading."""
    def __init__(self):
        self._agents = {
            "research": AgentSpec("research", "Research", "Breaks an objective into evidence questions."),
            "analyst": AgentSpec("analyst", "Analysis", "Structures findings and identifies unknowns."),
            "verifier": AgentSpec("verifier", "Verification", "Checks scope, assumptions, and unsupported claims."),
        }

    def list_agents(self):
        return list(self._agents.values())

    def get(self, agent_id):
        if agent_id not in self._agents:
            raise KeyError("AGENT_NOT_REGISTERED")
        return self._agents[agent_id]
