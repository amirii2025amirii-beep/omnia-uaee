"""Task lifecycle registry v1 - faithful port of the legacy
jarvis/trust/task_registry_v1.py into omnia_dev_engine.trust_core_v1
(OMNIA queue step 059, following docs/OMNIA_LEGACY_TREE_DISPOSITION_20261229.md
"gradual merge" plan and the pilot divergence report recorded in the
2026-12-30 session).

Port contract (verbatim from the legacy module, deliberately NOT merged
into task_registry.py or governed_task_registry.py - three different
contracts coexist, see the divergence report):
  - SQLite-backed, explicit db_path (default: <repo>/data/omnia_trust_core_v1.db)
  - 12-state machine (RECEIVED..UNKNOWN) with the legacy TRANSITIONS map
  - append-only event history (TASK_REGISTERED / TASK_UPDATED /
    TASK_STATE_TRANSITION) exposed via get_history()
  - legacy exception hierarchy and error codes preserved verbatim

The legacy jarvis tree stays untouched (zero runtime coupling).
"""

import json
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
from contextlib import contextmanager


class TaskRegistryError(Exception):
    pass


class DuplicateTaskError(TaskRegistryError):
    pass


class TaskNotFoundError(TaskRegistryError):
    pass


class InvalidTaskTransition(TaskRegistryError):
    pass


class TaskRegistry:
    SCHEMA_VERSION = "1.0"

    STATES = {
        "UNKNOWN",
        "RECEIVED",
        "PLANNED",
        "AUTHORIZED",
        "RUNNING",
        "VALIDATING",
        "COMPLETED",
        "NEEDS_APPROVAL",
        "BLOCKED",
        "FAILED",
        "ROLLED_BACK",
        "CANCELLED",
    }

    TRANSITIONS = {
        "RECEIVED": {"PLANNED", "BLOCKED", "CANCELLED"},
        "PLANNED": {
            "AUTHORIZED", "NEEDS_APPROVAL", "BLOCKED", "CANCELLED"
        },
        "AUTHORIZED": {"RUNNING", "BLOCKED", "CANCELLED"},
        "RUNNING": {
            "VALIDATING", "FAILED", "ROLLED_BACK", "CANCELLED"
        },
        "VALIDATING": {
            "COMPLETED", "FAILED", "ROLLED_BACK", "BLOCKED"
        },
        "NEEDS_APPROVAL": {"AUTHORIZED", "BLOCKED", "CANCELLED"},
        "BLOCKED": {"PLANNED", "CANCELLED"},
        "FAILED": set(),
        "ROLLED_BACK": set(),
        "COMPLETED": set(),
        "CANCELLED": set(),
        "UNKNOWN": set(),
    }

    def __init__(self, db_path=None):
        if db_path is None:
            root = Path(__file__).resolve().parents[2]
            db_path = root / "data" / "omnia_trust_core_v1.db"

        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @staticmethod
    def _now():
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _validate_text(value, field):
        if not isinstance(value, str) or not value.strip():
            raise TaskRegistryError(f"INVALID_{field.upper()}")
        if value != value.strip():
            raise TaskRegistryError(f"INVALID_{field.upper()}")
        return value

    def _connect(self):
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=10,
            isolation_level=None,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 10000")
        return conn

    @contextmanager
    def _transaction(self):
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _initialize(self):
        with self._connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS omnia_trust_tasks_v1 (
                    task_id TEXT PRIMARY KEY,
                    objective TEXT NOT NULL,
                    requesting_agent_id TEXT NOT NULL,
                    state TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    schema_version TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS omnia_trust_task_events_v1 (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    previous_state TEXT,
                    new_state TEXT,
                    actor TEXT NOT NULL,
                    reason TEXT,
                    event_timestamp TEXT NOT NULL,
                    FOREIGN KEY(task_id)
                        REFERENCES omnia_trust_tasks_v1(task_id)
                );

                CREATE INDEX IF NOT EXISTS
                    idx_omnia_task_events_task_id
                ON omnia_trust_task_events_v1(task_id);
            """)

    @staticmethod
    def _row_to_dict(row):
        if row is None:
            return None
        result = dict(row)
        result["metadata"] = json.loads(result.pop("metadata_json"))
        return result

    def register_task(
        self,
        task_id,
        objective,
        requesting_agent_id,
        state="RECEIVED",
        metadata=None,
    ):
        self._validate_text(task_id, "task_id")
        self._validate_text(objective, "objective")
        self._validate_text(requesting_agent_id, "requesting_agent_id")

        if state not in self.STATES:
            raise TaskRegistryError("INVALID_TASK_STATE")

        if metadata is None:
            metadata = {}
        if not isinstance(metadata, dict):
            raise TaskRegistryError("METADATA_MUST_BE_OBJECT")

        now = self._now()

        try:
            with self._transaction() as conn:
                conn.execute("""
                    INSERT INTO omnia_trust_tasks_v1 (
                        task_id, objective, requesting_agent_id,
                        state, metadata_json, created_at, updated_at,
                        schema_version
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    task_id, objective, requesting_agent_id,
                    state, json.dumps(metadata, sort_keys=True),
                    now, now, self.SCHEMA_VERSION,
                ))

                conn.execute("""
                    INSERT INTO omnia_trust_task_events_v1 (
                        task_id, event_type, previous_state,
                        new_state, actor, reason, event_timestamp
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    task_id, "TASK_REGISTERED", None, state,
                    requesting_agent_id, None, now,
                ))

        except sqlite3.IntegrityError as exc:
            raise DuplicateTaskError(task_id) from exc

        return self.get_task(task_id)

    def get_task(self, task_id):
        with self._connect() as conn:
            row = conn.execute("""
                SELECT * FROM omnia_trust_tasks_v1
                WHERE task_id = ?
            """, (task_id,)).fetchone()

        if row is None:
            raise TaskNotFoundError(task_id)
        return self._row_to_dict(row)

    def list_tasks(self, state=None, limit=100):
        if not isinstance(limit, int) or isinstance(limit, bool):
            raise TaskRegistryError("INVALID_LIMIT")
        if limit < 1 or limit > 1000:
            raise TaskRegistryError("LIMIT_OUT_OF_RANGE")
        if state is not None and state not in self.STATES:
            raise TaskRegistryError("INVALID_TASK_STATE")

        with self._connect() as conn:
            if state is None:
                rows = conn.execute("""
                    SELECT * FROM omnia_trust_tasks_v1
                    ORDER BY created_at, task_id LIMIT ?
                """, (limit,)).fetchall()
            else:
                rows = conn.execute("""
                    SELECT * FROM omnia_trust_tasks_v1
                    WHERE state = ?
                    ORDER BY created_at, task_id LIMIT ?
                """, (state, limit)).fetchall()

        return [self._row_to_dict(row) for row in rows]

    def update_task(self, task_id, objective=None, metadata=None):
        if objective is None and metadata is None:
            raise TaskRegistryError("NO_UPDATE_FIELDS")

        with self._transaction() as conn:
            row = conn.execute("""
                SELECT * FROM omnia_trust_tasks_v1
                WHERE task_id = ?
            """, (task_id,)).fetchone()

            if row is None:
                raise TaskNotFoundError(task_id)

            new_objective = row["objective"]
            new_metadata = json.loads(row["metadata_json"])

            if objective is not None:
                new_objective = self._validate_text(
                    objective, "objective"
                )

            if metadata is not None:
                if not isinstance(metadata, dict):
                    raise TaskRegistryError("METADATA_MUST_BE_OBJECT")
                new_metadata = metadata

            now = self._now()

            conn.execute("""
                UPDATE omnia_trust_tasks_v1
                SET objective = ?, metadata_json = ?, updated_at = ?
                WHERE task_id = ?
            """, (
                new_objective,
                json.dumps(new_metadata, sort_keys=True),
                now,
                task_id,
            ))

            conn.execute("""
                INSERT INTO omnia_trust_task_events_v1 (
                    task_id, event_type, previous_state,
                    new_state, actor, reason, event_timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                task_id, "TASK_UPDATED", row["state"],
                row["state"], "registry", None, now,
            ))

        return self.get_task(task_id)

    def transition_task(
        self, task_id, new_state, actor="registry", reason=None
    ):
        self._validate_text(actor, "actor")

        if reason is not None:
            self._validate_text(reason, "reason")

        if new_state not in self.STATES:
            raise InvalidTaskTransition("UNKNOWN_TARGET_STATE")

        with self._transaction() as conn:
            row = conn.execute("""
                SELECT state FROM omnia_trust_tasks_v1
                WHERE task_id = ?
            """, (task_id,)).fetchone()

            if row is None:
                raise TaskNotFoundError(task_id)

            old_state = row["state"]

            if new_state not in self.TRANSITIONS[old_state]:
                raise InvalidTaskTransition(
                    f"{old_state} -> {new_state}"
                )

            now = self._now()

            conn.execute("""
                UPDATE omnia_trust_tasks_v1
                SET state = ?, updated_at = ?
                WHERE task_id = ?
            """, (new_state, now, task_id))

            conn.execute("""
                INSERT INTO omnia_trust_task_events_v1 (
                    task_id, event_type, previous_state,
                    new_state, actor, reason, event_timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                task_id, "TASK_STATE_TRANSITION",
                old_state, new_state, actor, reason, now,
            ))

        return self.get_task(task_id)

    def get_history(self, task_id):
        self.get_task(task_id)

        with self._connect() as conn:
            rows = conn.execute("""
                SELECT * FROM omnia_trust_task_events_v1
                WHERE task_id = ?
                ORDER BY event_id
            """, (task_id,)).fetchall()

        return [dict(row) for row in rows]
