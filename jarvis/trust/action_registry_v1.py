import json
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
from contextlib import contextmanager


class ActionRegistryError(Exception):
    pass


class DuplicateActionError(ActionRegistryError):
    pass


class ActionNotFoundError(ActionRegistryError):
    pass


class InvalidActionTransition(ActionRegistryError):
    pass


class ActionRegistry:

    SCHEMA_VERSION = "1.0"

    EXECUTION_STATUSES = {
        "NOT_STARTED",
        "RUNNING",
        "SUCCEEDED",
        "FAILED",
        "CANCELLED",
        "UNKNOWN",
    }

    TRANSITIONS = {
        "NOT_STARTED": {"RUNNING", "CANCELLED"},
        "RUNNING": {"SUCCEEDED", "FAILED", "CANCELLED"},
        "SUCCEEDED": set(),
        "FAILED": set(),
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
    def _text(value, field):
        if not isinstance(value, str) or not value.strip():
            raise ActionRegistryError(
                f"INVALID_{field.upper()}"
            )
        if value != value.strip():
            raise ActionRegistryError(
                f"INVALID_{field.upper()}"
            )
        return value

    def _connect(self):
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=10,
            isolation_level=None,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 10000")
        conn.execute("PRAGMA foreign_keys = ON")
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
                CREATE TABLE IF NOT EXISTS
                omnia_trust_actions_v1 (
                    action_id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    requesting_agent_id TEXT NOT NULL,
                    requested_operation TEXT NOT NULL,
                    execution_status TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    schema_version TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS
                omnia_trust_action_events_v1 (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    action_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    previous_status TEXT,
                    new_status TEXT,
                    actor TEXT NOT NULL,
                    reason TEXT,
                    event_timestamp TEXT NOT NULL,
                    FOREIGN KEY(action_id)
                        REFERENCES omnia_trust_actions_v1(action_id)
                );

                CREATE INDEX IF NOT EXISTS
                idx_omnia_action_events_action_id
                ON omnia_trust_action_events_v1(action_id);
            """)

    @staticmethod
    def _convert(row):
        if row is None:
            return None

        result = dict(row)
        result["metadata"] = json.loads(
            result.pop("metadata_json")
        )
        return result

    def register_action(
        self,
        action_id,
        task_id,
        requesting_agent_id,
        requested_operation,
        metadata=None,
        execution_status="NOT_STARTED",
    ):
        self._text(action_id, "action_id")
        self._text(task_id, "task_id")
        self._text(requesting_agent_id, "requesting_agent_id")
        self._text(requested_operation, "requested_operation")

        if execution_status not in self.EXECUTION_STATUSES:
            raise ActionRegistryError(
                "INVALID_EXECUTION_STATUS"
            )

        if metadata is None:
            metadata = {}

        if not isinstance(metadata, dict):
            raise ActionRegistryError(
                "METADATA_MUST_BE_OBJECT"
            )

        try:
            metadata_json = json.dumps(
                metadata,
                sort_keys=True,
                allow_nan=False,
            )
        except (TypeError, ValueError) as exc:
            raise ActionRegistryError(
                "INVALID_METADATA"
            ) from exc

        now = self._now()

        try:
            with self._transaction() as conn:
                conn.execute("""
                    INSERT INTO omnia_trust_actions_v1 (
                        action_id,
                        task_id,
                        requesting_agent_id,
                        requested_operation,
                        execution_status,
                        metadata_json,
                        created_at,
                        updated_at,
                        schema_version
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    action_id,
                    task_id,
                    requesting_agent_id,
                    requested_operation,
                    execution_status,
                    metadata_json,
                    now,
                    now,
                    self.SCHEMA_VERSION,
                ))

                conn.execute("""
                    INSERT INTO omnia_trust_action_events_v1 (
                        action_id,
                        event_type,
                        previous_status,
                        new_status,
                        actor,
                        reason,
                        event_timestamp
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    action_id,
                    "ACTION_REGISTERED",
                    None,
                    execution_status,
                    requesting_agent_id,
                    None,
                    now,
                ))

        except sqlite3.IntegrityError as exc:
            raise DuplicateActionError(action_id) from exc

        return self.get_action(action_id)

    def get_action(self, action_id):
        with self._connect() as conn:
            row = conn.execute("""
                SELECT * FROM omnia_trust_actions_v1
                WHERE action_id = ?
            """, (action_id,)).fetchone()

        if row is None:
            raise ActionNotFoundError(action_id)

        return self._convert(row)

    def list_actions(self, task_id=None, limit=100):
        if (
            not isinstance(limit, int)
            or isinstance(limit, bool)
            or limit < 1
            or limit > 1000
        ):
            raise ActionRegistryError("INVALID_LIMIT")

        with self._connect() as conn:
            if task_id is None:
                rows = conn.execute("""
                    SELECT * FROM omnia_trust_actions_v1
                    ORDER BY created_at, action_id
                    LIMIT ?
                """, (limit,)).fetchall()
            else:
                self._text(task_id, "task_id")
                rows = conn.execute("""
                    SELECT * FROM omnia_trust_actions_v1
                    WHERE task_id = ?
                    ORDER BY created_at, action_id
                    LIMIT ?
                """, (task_id, limit)).fetchall()

        return [self._convert(row) for row in rows]

    def update_metadata(self, action_id, metadata):
        if not isinstance(metadata, dict):
            raise ActionRegistryError(
                "METADATA_MUST_BE_OBJECT"
            )

        try:
            metadata_json = json.dumps(
                metadata,
                sort_keys=True,
                allow_nan=False,
            )
        except (TypeError, ValueError) as exc:
            raise ActionRegistryError(
                "INVALID_METADATA"
            ) from exc

        with self._transaction() as conn:
            row = conn.execute("""
                SELECT execution_status
                FROM omnia_trust_actions_v1
                WHERE action_id = ?
            """, (action_id,)).fetchone()

            if row is None:
                raise ActionNotFoundError(action_id)

            now = self._now()

            conn.execute("""
                UPDATE omnia_trust_actions_v1
                SET metadata_json = ?, updated_at = ?
                WHERE action_id = ?
            """, (metadata_json, now, action_id))

            conn.execute("""
                INSERT INTO omnia_trust_action_events_v1 (
                    action_id,
                    event_type,
                    previous_status,
                    new_status,
                    actor,
                    reason,
                    event_timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                action_id,
                "ACTION_METADATA_UPDATED",
                row["execution_status"],
                row["execution_status"],
                "registry",
                None,
                now,
            ))

        return self.get_action(action_id)

    def record_execution_status(
        self,
        action_id,
        new_status,
        actor="registry",
        reason=None,
    ):
        self._text(actor, "actor")

        if reason is not None:
            self._text(reason, "reason")

        if new_status not in self.EXECUTION_STATUSES:
            raise InvalidActionTransition(
                "UNKNOWN_TARGET_STATUS"
            )

        with self._transaction() as conn:
            row = conn.execute("""
                SELECT execution_status
                FROM omnia_trust_actions_v1
                WHERE action_id = ?
            """, (action_id,)).fetchone()

            if row is None:
                raise ActionNotFoundError(action_id)

            old_status = row["execution_status"]

            if new_status not in self.TRANSITIONS[old_status]:
                raise InvalidActionTransition(
                    f"{old_status} -> {new_status}"
                )

            now = self._now()

            conn.execute("""
                UPDATE omnia_trust_actions_v1
                SET execution_status = ?, updated_at = ?
                WHERE action_id = ?
            """, (new_status, now, action_id))

            conn.execute("""
                INSERT INTO omnia_trust_action_events_v1 (
                    action_id,
                    event_type,
                    previous_status,
                    new_status,
                    actor,
                    reason,
                    event_timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                action_id,
                "EXECUTION_STATUS_RECORDED",
                old_status,
                new_status,
                actor,
                reason,
                now,
            ))

        return self.get_action(action_id)

    def get_history(self, action_id):
        self.get_action(action_id)

        with self._connect() as conn:
            rows = conn.execute("""
                SELECT * FROM omnia_trust_action_events_v1
                WHERE action_id = ?
                ORDER BY event_id
            """, (action_id,)).fetchall()

        return [dict(row) for row in rows]
