import json
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
from contextlib import contextmanager


class SourceRegistryError(Exception):
    pass


class DuplicateSourceError(SourceRegistryError):
    pass


class SourceNotFoundError(SourceRegistryError):
    pass


class SourceRegistry:

    SCHEMA_VERSION = "1.0"

    TRUST_STATUSES = {
        "UNKNOWN",
        "OBSERVED",
        "SUPPORTED",
        "VERIFIED",
        "STALE",
        "CONTRADICTED",
        "REVOKED",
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
            raise SourceRegistryError(
                f"INVALID_{field.upper()}"
            )
        if value != value.strip():
            raise SourceRegistryError(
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
                omnia_trust_sources_v1 (
                    source_id TEXT PRIMARY KEY,
                    source_type TEXT NOT NULL,
                    locator TEXT NOT NULL,
                    title TEXT,
                    publisher TEXT,
                    trust_status TEXT NOT NULL,
                    independence_group TEXT,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    schema_version TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS
                omnia_trust_source_events_v1 (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    previous_status TEXT,
                    new_status TEXT,
                    actor TEXT NOT NULL,
                    reason TEXT,
                    event_timestamp TEXT NOT NULL,
                    FOREIGN KEY(source_id)
                        REFERENCES omnia_trust_sources_v1(source_id)
                );

                CREATE INDEX IF NOT EXISTS
                idx_omnia_source_events_source_id
                ON omnia_trust_source_events_v1(source_id);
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

    @staticmethod
    def _metadata_json(metadata):
        if not isinstance(metadata, dict):
            raise SourceRegistryError(
                "METADATA_MUST_BE_OBJECT"
            )

        try:
            return json.dumps(
                metadata,
                sort_keys=True,
                allow_nan=False,
            )
        except (TypeError, ValueError) as exc:
            raise SourceRegistryError(
                "INVALID_METADATA"
            ) from exc

    def register_source(
        self,
        source_id,
        source_type,
        locator,
        title=None,
        publisher=None,
        metadata=None,
        independence_group=None,
    ):
        self._text(source_id, "source_id")
        self._text(source_type, "source_type")
        self._text(locator, "locator")

        if title is not None:
            self._text(title, "title")

        if publisher is not None:
            self._text(publisher, "publisher")

        if independence_group is not None:
            self._text(
                independence_group,
                "independence_group",
            )

        metadata_json = self._metadata_json(
            {} if metadata is None else metadata
        )

        now = self._now()

        try:
            with self._transaction() as conn:
                conn.execute("""
                    INSERT INTO omnia_trust_sources_v1 (
                        source_id,
                        source_type,
                        locator,
                        title,
                        publisher,
                        trust_status,
                        independence_group,
                        metadata_json,
                        created_at,
                        updated_at,
                        schema_version
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    source_id,
                    source_type,
                    locator,
                    title,
                    publisher,
                    "UNKNOWN",
                    independence_group,
                    metadata_json,
                    now,
                    now,
                    self.SCHEMA_VERSION,
                ))

                conn.execute("""
                    INSERT INTO omnia_trust_source_events_v1 (
                        source_id,
                        event_type,
                        previous_status,
                        new_status,
                        actor,
                        reason,
                        event_timestamp
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    source_id,
                    "SOURCE_REGISTERED",
                    None,
                    "UNKNOWN",
                    "registry",
                    None,
                    now,
                ))

        except sqlite3.IntegrityError as exc:
            raise DuplicateSourceError(source_id) from exc

        return self.get_source(source_id)

    def get_source(self, source_id):
        with self._connect() as conn:
            row = conn.execute("""
                SELECT * FROM omnia_trust_sources_v1
                WHERE source_id = ?
            """, (source_id,)).fetchone()

        if row is None:
            raise SourceNotFoundError(source_id)

        return self._convert(row)

    def list_sources(self, source_type=None, limit=100):
        if (
            not isinstance(limit, int)
            or isinstance(limit, bool)
            or limit < 1
            or limit > 1000
        ):
            raise SourceRegistryError("INVALID_LIMIT")

        with self._connect() as conn:
            if source_type is None:
                rows = conn.execute("""
                    SELECT * FROM omnia_trust_sources_v1
                    ORDER BY created_at, source_id
                    LIMIT ?
                """, (limit,)).fetchall()
            else:
                self._text(source_type, "source_type")
                rows = conn.execute("""
                    SELECT * FROM omnia_trust_sources_v1
                    WHERE source_type = ?
                    ORDER BY created_at, source_id
                    LIMIT ?
                """, (source_type, limit)).fetchall()

        return [self._convert(row) for row in rows]

    def update_source(
        self,
        source_id,
        locator=None,
        title=None,
        publisher=None,
        metadata=None,
        independence_group=None,
    ):
        if all(
            value is None
            for value in (
                locator,
                title,
                publisher,
                metadata,
                independence_group,
            )
        ):
            raise SourceRegistryError("NO_UPDATE_FIELDS")

        with self._transaction() as conn:
            row = conn.execute("""
                SELECT * FROM omnia_trust_sources_v1
                WHERE source_id = ?
            """, (source_id,)).fetchone()

            if row is None:
                raise SourceNotFoundError(source_id)

            new_locator = row["locator"]
            new_title = row["title"]
            new_publisher = row["publisher"]
            new_group = row["independence_group"]
            new_metadata = row["metadata_json"]

            if locator is not None:
                new_locator = self._text(locator, "locator")

            if title is not None:
                new_title = self._text(title, "title")

            if publisher is not None:
                new_publisher = self._text(
                    publisher, "publisher"
                )

            if independence_group is not None:
                new_group = self._text(
                    independence_group,
                    "independence_group",
                )

            if metadata is not None:
                new_metadata = self._metadata_json(metadata)

            now = self._now()

            conn.execute("""
                UPDATE omnia_trust_sources_v1
                SET locator = ?,
                    title = ?,
                    publisher = ?,
                    independence_group = ?,
                    metadata_json = ?,
                    updated_at = ?
                WHERE source_id = ?
            """, (
                new_locator,
                new_title,
                new_publisher,
                new_group,
                new_metadata,
                now,
                source_id,
            ))

            conn.execute("""
                INSERT INTO omnia_trust_source_events_v1 (
                    source_id,
                    event_type,
                    previous_status,
                    new_status,
                    actor,
                    reason,
                    event_timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                source_id,
                "SOURCE_UPDATED",
                row["trust_status"],
                row["trust_status"],
                "registry",
                None,
                now,
            ))

        return self.get_source(source_id)

    def record_trust_status(
        self,
        source_id,
        new_status,
        actor="registry",
        reason=None,
    ):
        self._text(actor, "actor")

        if reason is not None:
            self._text(reason, "reason")

        if new_status not in self.TRUST_STATUSES:
            raise SourceRegistryError(
                "INVALID_TRUST_STATUS"
            )

        with self._transaction() as conn:
            row = conn.execute("""
                SELECT trust_status
                FROM omnia_trust_sources_v1
                WHERE source_id = ?
            """, (source_id,)).fetchone()

            if row is None:
                raise SourceNotFoundError(source_id)

            old_status = row["trust_status"]

            now = self._now()

            conn.execute("""
                UPDATE omnia_trust_sources_v1
                SET trust_status = ?, updated_at = ?
                WHERE source_id = ?
            """, (new_status, now, source_id))

            conn.execute("""
                INSERT INTO omnia_trust_source_events_v1 (
                    source_id,
                    event_type,
                    previous_status,
                    new_status,
                    actor,
                    reason,
                    event_timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                source_id,
                "SOURCE_TRUST_STATUS_RECORDED",
                old_status,
                new_status,
                actor,
                reason,
                now,
            ))

        return self.get_source(source_id)

    def get_history(self, source_id):
        self.get_source(source_id)

        with self._connect() as conn:
            rows = conn.execute("""
                SELECT * FROM omnia_trust_source_events_v1
                WHERE source_id = ?
                ORDER BY event_id
            """, (source_id,)).fetchall()

        return [dict(row) for row in rows]
