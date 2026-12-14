from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Any

from omnia_dev_engine.trust_core_v1.external_attestation_hardening import (
    DEFAULT_EPISTEMIC_STATE,
)
from omnia_dev_engine.trust_core_v1.runtime_state_and_mode import RuntimeModeConfig


@dataclass(frozen=True)
class ComputeTarget:
    """Universal Compute Abstraction descriptor across local/light and external/full nodes."""

    target_id: str
    backend_kind: str  # e.g., "termux_local", "mock_sandbox", "remote_worker"
    max_concurrency: int = 1
    supports_live_external: bool = False


class UniversalIntelligenceOrchestrator:
    """Decomposes a mission into subtasks and routes them across agents and compute targets."""

    def plan_mission(
        self,
        *,
        mission_id: str,
        objective: str,
        subtasks: list[dict[str, Any]],
        compute_targets: list[ComputeTarget],
        mode_config: RuntimeModeConfig,
    ) -> dict[str, Any]:
        mode_info = mode_config.describe()
        live_active = bool(mode_info["live_external_active"])
        eligible_targets = [
            t for t in compute_targets if (t.supports_live_external or not live_active)
        ] or [ComputeTarget(target_id="fallback-local", backend_kind="termux_local")]

        assignments: list[dict[str, Any]] = []
        for idx, st in enumerate(subtasks):
            target = eligible_targets[idx % len(eligible_targets)]
            assignments.append(
                {
                    "subtask_id": st.get("subtask_id", f"{mission_id}-sub-{idx+1}"),
                    "assigned_agent": st.get("agent_id", f"agent-{idx+1}"),
                    "risk_level": st.get("risk_level", "MEDIUM"),
                    "compute_target": target.target_id,
                    "backend_kind": target.backend_kind,
                    "requires_authorization_gate": True,
                }
            )

        return {
            "mission_id": mission_id,
            "objective": objective,
            "mode": mode_info,
            "assignments": assignments,
            "self_attestation_allowed": False,
        }


class CollectiveIntelligenceSynthesizer:
    """Synthesizes agent outputs, flags conflicts, and produces candidate shared knowledge."""

    def synthesize(
        self,
        *,
        topic: str,
        contributions: list[dict[str, Any]],
        shared_origin_ids: set[str] | None = None,
    ) -> dict[str, Any]:
        shared_origins = shared_origin_ids or set()
        by_assertion: dict[str, list[str]] = {}
        origin_warnings: list[str] = []

        for item in contributions:
            agent_id = str(item.get("agent_id", "unknown-agent"))
            assertion = str(item.get("assertion", "")).strip()
            origin_id = str(item.get("origin_id", ""))
            if origin_id and origin_id in shared_origins:
                origin_warnings.append(f"SHARED_ORIGIN_DEPENDENT:{agent_id}:{origin_id}")
            if assertion:
                by_assertion.setdefault(assertion, []).append(agent_id)

        conflicted = len(by_assertion) > 1
        primary_claim = max(by_assertion.items(), key=lambda kv: len(kv[1]))[0] if by_assertion else ""
        payload = {
            "topic": topic,
            "candidate_claim": primary_claim,
            "supporters": by_assertion,
            "conflict_detected": conflicted,
            "origin_warnings": sorted(set(origin_warnings)),
            "epistemic_state": DEFAULT_EPISTEMIC_STATE,
            "verified": False,
        }
        digest = hashlib.sha256(
            json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        payload["knowledge_digest"] = digest
        return payload


class PersistentCollectiveMemory:
    """SQLite-backed shared memory for reusable candidate knowledge and execution traces."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS collective_knowledge (
                    knowledge_digest TEXT PRIMARY KEY,
                    topic TEXT NOT NULL,
                    candidate_claim TEXT NOT NULL,
                    conflict_detected INTEGER NOT NULL,
                    epistemic_state TEXT NOT NULL,
                    verified INTEGER NOT NULL,
                    payload_json TEXT NOT NULL,
                    stored_at_utc TEXT NOT NULL
                )
                """
            )

    def store_knowledge(self, entry: dict[str, Any]) -> str:
        digest = str(entry["knowledge_digest"])
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO collective_knowledge (
                    knowledge_digest, topic, candidate_claim, conflict_detected,
                    epistemic_state, verified, payload_json, stored_at_utc
                ) VALUES (?, ?, ?, ?, ?, 0, ?, ?)
                """,
                (
                    digest,
                    str(entry.get("topic", "")),
                    str(entry.get("candidate_claim", "")),
                    1 if entry.get("conflict_detected") else 0,
                    DEFAULT_EPISTEMIC_STATE,
                    json.dumps(entry, ensure_ascii=False, sort_keys=True),
                    now_iso,
                ),
            )
        return digest

    def list_by_topic(self, topic: str) -> list[dict[str, Any]]:
        cur = self._conn.cursor()
        rows = cur.execute(
            "SELECT payload_json FROM collective_knowledge WHERE topic = ? ORDER BY stored_at_utc DESC",
            (topic,),
        ).fetchall()
        return [json.loads(r[0]) for r in rows]

    def close(self) -> None:
        self._conn.close()
