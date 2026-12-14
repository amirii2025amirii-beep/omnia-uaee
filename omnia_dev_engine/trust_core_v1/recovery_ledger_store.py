from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any

from omnia_dev_engine.trust_core_v1.external_attestation_hardening import (
    DEFAULT_EPISTEMIC_STATE,
)


class PersistentRecoveryLedgerStore:
    """SQLite-backed ledger for checkpoint hold/rollback drift recovery decisions."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS recovery_decisions (
                    recovery_sha256 TEXT PRIMARY KEY,
                    mission_id TEXT NOT NULL,
                    checkpoint_sha256 TEXT NOT NULL,
                    recovery_action TEXT NOT NULL,
                    drift_detected INTEGER NOT NULL,
                    authorization TEXT NOT NULL,
                    verified INTEGER NOT NULL,
                    epistemic_state TEXT NOT NULL,
                    decision_json TEXT NOT NULL,
                    recorded_at_utc TEXT NOT NULL
                )
                """
            )

    def record_decision(self, decision: dict[str, Any]) -> str:
        rec_sha = str(decision["recovery_sha256"])
        now_iso = datetime.now(timezone.utc).isoformat()
        locked_decision = {
            **decision,
            "authorization": "DENIED",
            "verified": False,
            "epistemic_state": DEFAULT_EPISTEMIC_STATE,
        }
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO recovery_decisions (
                    recovery_sha256, mission_id, checkpoint_sha256, recovery_action,
                    drift_detected, authorization, verified, epistemic_state,
                    decision_json, recorded_at_utc
                ) VALUES (?, ?, ?, ?, ?, 'DENIED', 0, ?, ?, ?)
                """,
                (
                    rec_sha,
                    str(locked_decision.get("mission_id", "")),
                    str(locked_decision.get("checkpoint_sha256", "")),
                    str(locked_decision.get("recovery_action", "ALIGNED_HOLD")),
                    1 if locked_decision.get("drift_detected") else 0,
                    DEFAULT_EPISTEMIC_STATE,
                    json.dumps(locked_decision, ensure_ascii=False, sort_keys=True),
                    now_iso,
                ),
            )
        return rec_sha

    def list_by_mission(self, mission_id: str) -> list[dict[str, Any]]:
        cur = self._conn.cursor()
        rows = cur.execute(
            """
            SELECT decision_json FROM recovery_decisions
            WHERE mission_id = ?
            ORDER BY recorded_at_utc DESC
            """,
            (mission_id,),
        ).fetchall()
        return [json.loads(r[0]) for r in rows]

    def close(self) -> None:
        self._conn.close()
