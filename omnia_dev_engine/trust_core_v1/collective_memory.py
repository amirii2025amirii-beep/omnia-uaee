from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime
from omnia_dev_engine.trust_core_v1.universal_data_model import canonical_digest

ACTION_TYPE = "MEMORY:WRITE"
SCOPE = "memory:write"
EXECUTOR_KIND = "MEMORY"


@dataclass(frozen=True)
class MemoryEntry:
    entry_id: str
    agent_id: str
    key: str
    content: str
    created_at: str
    refs: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for name in ("entry_id", "agent_id", "key", "content", "created_at"):
            if not getattr(self, name).strip():
                raise ValueError(f"MEMORY_{name.upper()}_REQUIRED")
        if any(not r.strip() for r in self.refs):
            raise ValueError("MEMORY_REF_EMPTY")

    def payload(self) -> dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "agent_id": self.agent_id,
            "key": self.key,
            "content": self.content,
            "created_at": self.created_at,
            "refs": list(self.refs),
        }


class CollectiveMemoryStore:
    """Append-only, hash-chained JSONL store for shared agent memory."""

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
            self._by_id[entry["entry"]["entry_id"]] = entry

    def append(self, entry: MemoryEntry, receipt_digest: str) -> dict[str, Any]:
        prev = self._entries[-1]["entry_hash"] if self._entries else ""
        body = {
            "entry": entry.payload(),
            "receipt_digest": receipt_digest,
            "prev_entry_hash": prev,
        }
        stored = dict(body)
        stored["entry_hash"] = canonical_digest(body)
        self._entries.append(stored)
        self._by_id[entry.entry_id] = stored
        with self._path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(stored, ensure_ascii=False, sort_keys=True) + "\n")
        return stored

    def has(self, entry_id: str) -> bool:
        return entry_id in self._by_id

    def get(self, entry_id: str) -> dict[str, Any] | None:
        return self._by_id.get(entry_id)

    def entries(self, key: str | None = None, agent_id: str | None = None) -> list[dict[str, Any]]:
        result = self._entries
        if key is not None:
            result = [e for e in result if e["entry"]["key"] == key]
        if agent_id is not None:
            result = [e for e in result if e["entry"]["agent_id"] == agent_id]
        return list(result)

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


class GovernedCollectiveMemory:
    """Records shared memory writes as signed, replay-protected governed receipts."""

    def __init__(self, runtime: GovernedRuntime, store: CollectiveMemoryStore) -> None:
        self._runtime = runtime
        self._store = store
        runtime.register_executor(EXECUTOR_KIND, self._handle)

    def allow_writing(self) -> None:
        self._runtime.add_rule(PolicyRule(
            rule_id="ALLOW-MEMORY-WRITE",
            action_type=ACTION_TYPE,
            risk_level="LOW",
            verdict="ALLOW",
            allowed_scopes=(),
            description="allow shared memory writes into the signed ledger",
        ))

    def _handle(self, arguments: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(arguments, dict):
            raise ValueError("MEMORY_PAYLOAD_MUST_BE_OBJECT")
        entry = arguments.get("entry")
        if not isinstance(entry, dict):
            raise ValueError("MEMORY_ENTRY_REQUIRED")
        missing = [k for k in ("entry_id", "agent_id", "key", "content", "created_at") if k not in entry]
        if missing:
            raise ValueError(f"MEMORY_PAYLOAD_INCOMPLETE:{','.join(missing)}")
        return dict(arguments)

    def write(
        self,
        *,
        execution_id: str,
        entry: MemoryEntry,
        risk_level: str = "LOW",
    ) -> dict[str, Any]:
        if self._store.has(entry.entry_id):
            raise ValueError(f"DUPLICATE_ENTRY_ID:{entry.entry_id}")
        delegated = ("node:", "mem:")
        dangling = [
            r for r in entry.refs
            if not r.startswith(delegated) and not self._store.has(r)
        ]
        if dangling:
            raise ValueError(f"DANGLING_REF:{','.join(dangling)}")
        rec = self._runtime.execute(
            execution_id=execution_id,
            subject_id=entry.agent_id,
            action_type=ACTION_TYPE,
            scope=SCOPE,
            risk_level=risk_level,
            executor_kind=EXECUTOR_KIND,
            arguments={"entry": entry.payload()},
        )
        if rec.status != "EXECUTED":
            return {"status": rec.status, "stored": None, "error_note": rec.error_note, "receipt": rec}
        stored = self._store.append(entry, rec.output_digest)
        return {"status": rec.status, "stored": stored, "error_note": rec.error_note, "receipt": rec}

    def has(self, entry_id: str) -> bool:
        return self._store.has(entry_id)

    def get(self, entry_id: str) -> dict[str, Any] | None:
        return self._store.get(entry_id)

    def all_entries(self) -> list[dict[str, Any]]:
        return self._store.entries()

    def read(self, key: str, agent_id: str | None = None) -> list[dict[str, Any]]:
        return self._store.entries(key=key, agent_id=agent_id)

    def latest(self, key: str) -> dict[str, Any] | None:
        matches = self._store.entries(key=key)
        return matches[-1] if matches else None

    def count(self) -> int:
        return self._store.count()

    def verify_chain(self) -> bool:
        return self._store.verify_chain()
