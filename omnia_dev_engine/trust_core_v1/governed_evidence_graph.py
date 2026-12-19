from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime
from omnia_dev_engine.trust_core_v1.universal_data_model import canonical_digest

ACTION_TYPE = "EVIDENCE:RECORD"
SCOPE = "evidence:record"
EXECUTOR_KIND = "EVIDENCE"

NODE_KINDS: tuple[str, ...] = ("CLAIM", "EVIDENCE", "SOURCE", "CONFLICT")


@dataclass(frozen=True)
class EvidenceNode:
    node_id: str
    kind: str
    content: str
    created_at: str
    refs: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.node_id.strip():
            raise ValueError("NODE_ID_REQUIRED")
        if self.kind not in NODE_KINDS:
            raise ValueError(f"UNSUPPORTED_NODE_KIND:{self.kind}")
        if not self.content.strip():
            raise ValueError("NODE_CONTENT_REQUIRED")
        if not self.created_at.strip():
            raise ValueError("NODE_TIMESTAMP_REQUIRED")
        if any(not r.strip() for r in self.refs):
            raise ValueError("NODE_REF_EMPTY")

    def payload(self) -> dict[str, Any]:
        return {
            "node_id": self.node_id,
            "kind": self.kind,
            "content": self.content,
            "created_at": self.created_at,
            "refs": list(self.refs),
        }


class EvidenceGraphStore:
    """Append-only, hash-chained JSONL store for evidence graph nodes."""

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
            self._by_id[entry["node"]["node_id"]] = entry

    def append(self, node: EvidenceNode, receipt_digest: str) -> dict[str, Any]:
        prev = self._entries[-1]["entry_hash"] if self._entries else ""
        body = {
            "node": node.payload(),
            "receipt_digest": receipt_digest,
            "prev_entry_hash": prev,
        }
        entry = dict(body)
        entry["entry_hash"] = canonical_digest(body)
        self._entries.append(entry)
        self._by_id[node.node_id] = entry
        with self._path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
        return entry

    def has(self, node_id: str) -> bool:
        return node_id in self._by_id

    def get(self, node_id: str) -> dict[str, Any] | None:
        return self._by_id.get(node_id)

    def nodes(self, kind: str | None = None) -> list[dict[str, Any]]:
        if kind is None:
            return list(self._entries)
        return [e for e in self._entries if e["node"]["kind"] == kind]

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


class GovernedEvidenceGraph:
    """Records evidence graph nodes as signed, replay-protected governed receipts."""

    def __init__(self, runtime: GovernedRuntime, store: EvidenceGraphStore) -> None:
        self._runtime = runtime
        self._store = store
        runtime.register_executor(EXECUTOR_KIND, self._handle)

    def allow_recording(self) -> None:
        self._runtime.add_rule(PolicyRule(
            rule_id="ALLOW-EVIDENCE-RECORD",
            action_type=ACTION_TYPE,
            risk_level="LOW",
            verdict="ALLOW",
            allowed_scopes=(),
            description="allow evidence graph nodes into the signed ledger",
        ))

    def _handle(self, arguments: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(arguments, dict):
            raise ValueError("EVIDENCE_PAYLOAD_MUST_BE_OBJECT")
        node = arguments.get("node")
        if not isinstance(node, dict):
            raise ValueError("EVIDENCE_NODE_REQUIRED")
        missing = [k for k in ("node_id", "kind", "content", "created_at") if k not in node]
        if missing:
            raise ValueError(f"EVIDENCE_PAYLOAD_INCOMPLETE:{','.join(missing)}")
        return dict(arguments)

    def record_node(
        self,
        *,
        execution_id: str,
        subject_id: str,
        node: EvidenceNode,
        risk_level: str = "LOW",
    ) -> dict[str, Any]:
        if self._store.has(node.node_id):
            raise ValueError(f"DUPLICATE_NODE_ID:{node.node_id}")
        dangling = [r for r in node.refs if not self._store.has(r)]
        if dangling:
            raise ValueError(f"DANGLING_REF:{','.join(dangling)}")
        rec = self._runtime.execute(
            execution_id=execution_id,
            subject_id=subject_id,
            action_type=ACTION_TYPE,
            scope=SCOPE,
            risk_level=risk_level,
            executor_kind=EXECUTOR_KIND,
            arguments={"node": node.payload()},
        )
        if rec.status != "EXECUTED":
            return {"status": rec.status, "entry": None, "error_note": rec.error_note, "receipt": rec}
        entry = self._store.append(node, rec.output_digest)
        return {"status": rec.status, "entry": entry, "error_note": rec.error_note, "receipt": rec}

    def verify_node_recorded(self, node: EvidenceNode, *, execution_id: str) -> bool:
        expected = canonical_digest({"node": node.payload()})
        for rec in self._runtime.receipts():
            if (
                rec.execution_id == execution_id
                and rec.executor_kind == EXECUTOR_KIND
                and rec.status == "EXECUTED"
                and rec.output_digest == expected
            ):
                return True
        return False

    def has(self, node_id: str) -> bool:
        return self._store.has(node_id)

    def nodes(self, kind: str | None = None) -> list[dict[str, Any]]:
        return self._store.nodes(kind)

    def verify_chain(self) -> bool:
        return self._store.verify_chain()

    def count(self) -> int:
        return self._store.count()
