from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Literal

from omnia_dev_engine.trust_core_v1.external_attestation_hardening import ReplayGuard


RuntimeMode = Literal["offline_mock", "live_external"]


@dataclass(frozen=True)
class RuntimeModeConfig:
    """Explicit execution mode boundary without weakening governance locks."""

    mode: RuntimeMode = "offline_mock"
    allow_live_external_connectors: bool = False
    enforce_default_deny: bool = True
    require_external_attestation_for_promotion: bool = True

    def describe(self) -> dict[str, object]:
        effective_live = self.mode == "live_external" and self.allow_live_external_connectors
        return {
            "mode": self.mode,
            "live_external_active": effective_live,
            "default_deny": self.enforce_default_deny,
            "epistemic_promotion_requires_external_gate_05": self.require_external_attestation_for_promotion,
        }


class SqliteReplayGuard(ReplayGuard):
    """Durable SQLite-backed replay guard that survives restarts and new sessions."""

    def __init__(self, db_path: str | Path) -> None:
        super().__init__()
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._init_schema()
        self._load_existing()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS replay_records (
                    record_id TEXT PRIMARY KEY,
                    nonce TEXT,
                    recorded_at_utc TEXT NOT NULL
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS replay_nonces (
                    nonce TEXT PRIMARY KEY,
                    record_id TEXT NOT NULL,
                    recorded_at_utc TEXT NOT NULL
                )
                """
            )

    def _load_existing(self) -> None:
        cur = self._conn.cursor()
        for (rid,) in cur.execute("SELECT record_id FROM replay_records"):
            self.seen_record_ids.add(rid)
        for (nonce,) in cur.execute("SELECT nonce FROM replay_nonces"):
            self.seen_nonces.add(nonce)

    def check_and_record(self, record_id: str, nonce: str | None) -> tuple[bool, list[str]]:
        ok, reasons = super().check_and_record(record_id, nonce)
        if not ok:
            return False, reasons

        now_iso = datetime.now(timezone.utc).isoformat()
        with self._conn:
            self._conn.execute(
                """
                INSERT OR IGNORE INTO replay_records (record_id, nonce, recorded_at_utc)
                VALUES (?, ?, ?)
                """,
                (record_id, nonce, now_iso),
            )
            if nonce is not None:
                self._conn.execute(
                    """
                    INSERT OR IGNORE INTO replay_nonces (nonce, record_id, recorded_at_utc)
                    VALUES (?, ?, ?)
                    """,
                    (nonce, record_id, now_iso),
                )
        return True, []

    def export_summary(self) -> str:
        return json.dumps(
            {
                "db_path": str(self.db_path),
                "seen_records_count": len(self.seen_record_ids),
                "seen_nonces_count": len(self.seen_nonces),
            },
            ensure_ascii=False,
        )

    def close(self) -> None:
        self._conn.close()
