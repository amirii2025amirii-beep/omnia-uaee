from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any

from omnia_dev_engine.trust_core_v1.external_attestation_hardening import (
    DEFAULT_EPISTEMIC_STATE,
)


class PersistentExecutionEnvelopeStore:
    """SQLite-backed store for structured ExecutionEnvelope records across sessions."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS execution_envelopes (
                    envelope_id TEXT PRIMARY KEY,
                    mission_id TEXT NOT NULL,
                    subtask_id TEXT NOT NULL,
                    execution_lane TEXT NOT NULL,
                    authorization TEXT NOT NULL,
                    verified INTEGER NOT NULL,
                    epistemic_state TEXT NOT NULL,
                    envelope_sha256 TEXT NOT NULL,
                    envelope_json TEXT NOT NULL,
                    recorded_at_utc TEXT NOT NULL
                )
                """
            )

    def save_envelopes(self, envelopes: list[dict[str, Any]]) -> list[str]:
        saved_ids: list[str] = []
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._conn:
            for env in envelopes:
                env_id = str(env["envelope_id"])
                locked_env = {
                    **env,
                    "authorization": "DENIED",
                    "verified": False,
                    "epistemic_state": DEFAULT_EPISTEMIC_STATE,
                }
                self._conn.execute(
                    """
                    INSERT OR REPLACE INTO execution_envelopes (
                        envelope_id, mission_id, subtask_id, execution_lane,
                        authorization, verified, epistemic_state,
                        envelope_sha256, envelope_json, recorded_at_utc
                    ) VALUES (?, ?, ?, ?, 'DENIED', 0, ?, ?, ?, ?)
                    """,
                    (
                        env_id,
                        str(locked_env.get("mission_id", "")),
                        str(locked_env.get("subtask_id", "")),
                        str(locked_env.get("execution_lane", "SIMULATED_LOCAL")),
                        DEFAULT_EPISTEMIC_STATE,
                        str(locked_env.get("envelope_sha256", "")),
                        json.dumps(locked_env, ensure_ascii=False, sort_keys=True),
                        now_iso,
                    ),
                )
                saved_ids.append(env_id)
        return saved_ids

    def list_by_mission(self, mission_id: str) -> list[dict[str, Any]]:
        cur = self._conn.cursor()
        rows = cur.execute(
            """
            SELECT envelope_json FROM execution_envelopes
            WHERE mission_id = ?
            ORDER BY envelope_id ASC
            """,
            (mission_id,),
        ).fetchall()
        return [json.loads(r[0]) for r in rows]

    def close(self) -> None:
        self._conn.close()
