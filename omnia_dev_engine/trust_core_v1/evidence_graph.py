from __future__ import annotations

import json
import sqlite3
from typing import Any

from omnia_dev_engine.trust_core_v1.universal_data_model import _require_non_empty, _require_timestamp

ALLOWED_GRAPH_RELATIONS: tuple[str, ...] = (
    "GENERATED",
    "DERIVED_FROM",
    "SUPPORTS",
    "CONTRADICTS",
    "DEPENDS_ON",
    "VALIDATES",
    "AUTHORIZES",
    "EXECUTES",
    "RECORDS",
    "SUPERSEDES",
    "REVOKES",
)


class SQLiteEvidenceGraph:
    """SQLite-backed relational/graph store for Trust Core v1 entities and provenance edges."""

    def __init__(self, db_path: str = ":memory:") -> None:
        self.db_path = db_path
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS nodes (
                    node_id TEXT PRIMARY KEY,
                    node_type TEXT NOT NULL,
                    label TEXT NOT NULL,
                    epistemic_state TEXT NOT NULL DEFAULT 'UNKNOWN',
                    created_at TEXT NOT NULL,
                    metadata_json TEXT NOT NULL DEFAULT '{}'
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS edges (
                    edge_id TEXT PRIMARY KEY,
                    src_node_id TEXT NOT NULL,
                    relation TEXT NOT NULL,
                    dst_node_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    FOREIGN KEY(src_node_id) REFERENCES nodes(node_id),
                    FOREIGN KEY(dst_node_id) REFERENCES nodes(node_id)
                )
                """
            )

    def upsert_node(
        self,
        node_id: str,
        node_type: str,
        label: str,
        created_at: str,
        epistemic_state: str = "UNKNOWN",
        metadata: dict[str, Any] | None = None,
    ) -> None:
        _require_non_empty(node_id, "node_id")
        _require_non_empty(node_type, "node_type")
        _require_non_empty(label, "label")
        _require_timestamp(created_at, "created_at")
        meta_str = json.dumps(metadata or {}, sort_keys=True, ensure_ascii=False)
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO nodes (node_id, node_type, label, epistemic_state, created_at, metadata_json)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(node_id) DO UPDATE SET
                    node_type=excluded.node_type,
                    label=excluded.label,
                    epistemic_state=excluded.epistemic_state,
                    metadata_json=excluded.metadata_json
                """,
                (node_id.strip(), node_type.strip(), label.strip(), epistemic_state.strip(), created_at, meta_str),
            )

    def add_edge(
        self,
        edge_id: str,
        src_node_id: str,
        relation: str,
        dst_node_id: str,
        created_at: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        _require_non_empty(edge_id, "edge_id")
        _require_non_empty(src_node_id, "src_node_id")
        _require_non_empty(relation, "relation")
        _require_non_empty(dst_node_id, "dst_node_id")
        _require_timestamp(created_at, "created_at")
        rel = relation.strip()
        if rel not in ALLOWED_GRAPH_RELATIONS:
            raise ValueError(f"Unsupported graph relation: {rel}")
        for nid in (src_node_id.strip(), dst_node_id.strip()):
            cur = self._conn.execute("SELECT 1 FROM nodes WHERE node_id = ?", (nid,)).fetchone()
            if cur is None:
                raise KeyError(f"Graph node does not exist: {nid}")
        meta_str = json.dumps(metadata or {}, sort_keys=True, ensure_ascii=False)
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO edges (edge_id, src_node_id, relation, dst_node_id, created_at, metadata_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (edge_id.strip(), src_node_id.strip(), rel, dst_node_id.strip(), created_at, meta_str),
            )

    def get_node(self, node_id: str) -> dict[str, Any]:
        row = self._conn.execute("SELECT * FROM nodes WHERE node_id = ?", (node_id.strip(),)).fetchone()
        if row is None:
            raise KeyError(f"Unknown node_id: {node_id}")
        return {
            "node_id": row["node_id"],
            "node_type": row["node_type"],
            "label": row["label"],
            "epistemic_state": row["epistemic_state"],
            "created_at": row["created_at"],
            "metadata": json.loads(row["metadata_json"]),
        }

    def outgoing_edges(self, node_id: str, relation: str | None = None) -> list[dict[str, Any]]:
        if relation:
            rows = self._conn.execute(
                "SELECT * FROM edges WHERE src_node_id = ? AND relation = ? ORDER BY created_at ASC",
                (node_id.strip(), relation.strip()),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM edges WHERE src_node_id = ? ORDER BY created_at ASC",
                (node_id.strip(),),
            ).fetchall()
        return [dict(r) for r in rows]

    def reachable_ancestors(self, node_id: str) -> list[str]:
        """Traverse incoming/reverse edges (e.g. claim <- evidence <- source) to find origin candidates."""
        self.get_node(node_id)
        visited: set[str] = set()
        queue: list[str] = [node_id.strip()]
        ancestors: list[str] = []
        while queue:
            curr = queue.pop(0)
            rows = self._conn.execute("SELECT src_node_id FROM edges WHERE dst_node_id = ?", (curr,)).fetchall()
            for r in rows:
                src = r["src_node_id"]
                if src not in visited:
                    visited.add(src)
                    ancestors.append(src)
                    queue.append(src)
        return ancestors

    def close(self) -> None:
        self._conn.close()
