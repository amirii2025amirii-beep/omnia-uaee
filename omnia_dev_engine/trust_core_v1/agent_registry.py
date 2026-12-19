from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime
from omnia_dev_engine.trust_core_v1.universal_data_model import canonical_digest

ACTION_TYPE = "AGENT:REGISTER"
SCOPE = "agent:register"
EXECUTOR_KIND = "AGENT"

ROLES: tuple[str, ...] = ("PLANNER", "WORKER", "VALIDATOR", "AUDITOR")


@dataclass(frozen=True)
class AgentProfile:
    agent_id: str
    role: str
    created_at: str
    capabilities: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.agent_id.strip():
            raise ValueError("AGENT_ID_REQUIRED")
        if self.role not in ROLES:
            raise ValueError(f"UNSUPPORTED_ROLE:{self.role}")
        if not self.created_at.strip():
            raise ValueError("AGENT_TIMESTAMP_REQUIRED")
        if any(not c.strip() for c in self.capabilities):
            raise ValueError("AGENT_CAPABILITY_EMPTY")

    def payload(self) -> dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "role": self.role,
            "created_at": self.created_at,
            "capabilities": list(self.capabilities),
        }


class AgentRegistryStore:
    """Append-only, hash-chained JSONL store for agent identities."""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._entries: list[dict[str, Any]] = []
        self._by_id: dict[str, dict[str, Any]] = {}
        if self._path.exists():
            self._load()

    def _load(self) -> None:
        for line in self._path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            entry = json.loads(line)
            self._entries.append(entry)
            self._by_id[entry["agent"]["agent_id"]] = entry

    def append(self, profile: AgentProfile, receipt_digest: str) -> dict[str, Any]:
        prev = self._entries[-1]["entry_hash"] if self._entries else ""
        body = {
            "agent": profile.payload(),
            "receipt_digest": receipt_digest,
            "prev_entry_hash": prev,
        }
        stored = dict(body)
        stored["entry_hash"] = canonical_digest(body)
        self._entries.append(stored)
        self._by_id[profile.agent_id] = stored
        with self._path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(stored, ensure_ascii=False, sort_keys=True) + "\n")
        return stored

    def has(self, agent_id: str) -> bool:
        return agent_id in self._by_id

    def get(self, agent_id: str) -> dict[str, Any] | None:
        return self._by_id.get(agent_id)

    def list(self, role: str | None = None) -> list[dict[str, Any]]:
        if role is None:
            return list(self._entries)
        return [e for e in self._entries if e["agent"]["role"] == role]

    def count(self) -> int:
        return len(self._entries)

    def verify_chain(self) -> bool:
        prev = ""
        for entry in self._entries:
            body = {k: v for k, v in entry.items() if k != "entry_hash"}
            if entry["prev_entry_hash"] != prev:
                return False
            if entry["entry_hash"] != canonical_digest(body):
                return False
            prev = entry["entry_hash"]
        return True


class GovernedAgentRegistry:
    """Registers agent identities as signed, replay-protected governed receipts."""

    def __init__(self, runtime: GovernedRuntime, store: AgentRegistryStore) -> None:
        self._runtime = runtime
        self._store = store
        runtime.register_executor(EXECUTOR_KIND, self._handle)

    def allow_registration(self) -> None:
        self._runtime.add_rule(PolicyRule(
            rule_id="ALLOW-AGENT-REGISTER",
            action_type=ACTION_TYPE,
            risk_level="LOW",
            verdict="ALLOW",
            allowed_scopes=(),
            description="allow agent identity registration into the signed ledger",
        ))

    def _handle(self, arguments: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(arguments, dict):
            raise ValueError("AGENT_PAYLOAD_MUST_BE_OBJECT")
        agent = arguments.get("agent")
        if not isinstance(agent, dict):
            raise ValueError("AGENT_PROFILE_REQUIRED")
        missing = [k for k in ("agent_id", "role", "created_at") if k not in agent]
        if missing:
            raise ValueError(f"AGENT_PAYLOAD_INCOMPLETE:{','.join(missing)}")
        return dict(arguments)

    def register(
        self,
        *,
        execution_id: str,
        profile: AgentProfile,
        risk_level: str = "LOW",
    ) -> dict[str, Any]:
        if self._store.has(profile.agent_id):
            raise ValueError(f"DUPLICATE_AGENT_ID:{profile.agent_id}")
        rec = self._runtime.execute(
            execution_id=execution_id,
            subject_id=profile.agent_id,
            action_type=ACTION_TYPE,
            scope=SCOPE,
            risk_level=risk_level,
            executor_kind=EXECUTOR_KIND,
            arguments={"agent": profile.payload()},
        )
        if rec.status != "EXECUTED":
            return {"status": rec.status, "stored": None, "error_note": rec.error_note, "receipt": rec}
        stored = self._store.append(profile, rec.output_digest)
        return {"status": rec.status, "stored": stored, "error_note": rec.error_note, "receipt": rec}

    def get(self, agent_id: str) -> dict[str, Any] | None:
        return self._store.get(agent_id)

    def has(self, agent_id: str) -> bool:
        return self._store.has(agent_id)

    def list(self, role: str | None = None) -> list[dict[str, Any]]:
        return self._store.list(role)

    def count(self) -> int:
        return self._store.count()

    def verify_chain(self) -> bool:
        return self._store.verify_chain()
