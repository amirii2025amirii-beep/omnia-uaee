from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Optional


DB_PATH = Path(__file__).resolve().parents[2] / "data" / "omnia_claim_engine_v1.db"
NAMESPACE = uuid.UUID("c7d7e8f0-9c31-4c45-8b70-3b4eaf6a2101")


class EpistemicStatus(str, Enum):
    UNKNOWN = "UNKNOWN"
    OBSERVED = "OBSERVED"
    SUPPORTED = "SUPPORTED"
    CONTRADICTED = "CONTRADICTED"
    CONFLICTED = "CONFLICTED"
    VERIFIED = "VERIFIED"
    STALE = "STALE"
    REVOKED = "REVOKED"


class ClaimRelation(str, Enum):
    SUPPORTS = "SUPPORTS"
    CONTRADICTS = "CONTRADICTS"
    REFINES = "REFINES"
    SUPERSEDES = "SUPERSEDES"
    DEPENDS_ON = "DEPENDS_ON"


class ClaimEngineError(Exception):
    pass


class InvalidTransition(ClaimEngineError):
    pass


class ClaimEngine:
    TRANSITIONS = {
        "UNKNOWN": {"OBSERVED", "SUPPORTED", "CONTRADICTED", "CONFLICTED", "STALE", "REVOKED"},
        "OBSERVED": {"SUPPORTED", "CONTRADICTED", "CONFLICTED", "VERIFIED", "STALE", "REVOKED"},
        "SUPPORTED": {"CONTRADICTED", "CONFLICTED", "VERIFIED", "STALE", "REVOKED"},
        "CONTRADICTED": {"SUPPORTED", "CONFLICTED", "STALE", "REVOKED"},
        "CONFLICTED": {"SUPPORTED", "CONTRADICTED", "VERIFIED", "STALE", "REVOKED"},
        "VERIFIED": {"CONFLICTED", "STALE", "REVOKED"},
        "STALE": {"OBSERVED", "SUPPORTED", "CONTRADICTED", "CONFLICTED", "REVOKED"},
        "REVOKED": set(),
    }

    def __init__(self, db_path: Optional[str | Path] = None):
        self.db_path = Path(db_path) if db_path else DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self):
        db = sqlite3.connect(self.db_path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA busy_timeout = 10000")
        return db

    @staticmethod
    def _timestamp(value: Optional[str] = None) -> str:
        if value is None:
            return datetime.now(timezone.utc).isoformat()
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except (TypeError, ValueError) as exc:
            raise ValueError("timestamp must be ISO-8601") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("timestamp must include a timezone")
        return parsed.astimezone(timezone.utc).isoformat()

    def _initialize(self):
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS claims (
                    claim_id TEXT PRIMARY KEY,
                    claim_text TEXT NOT NULL,
                    claim_type TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    issuer_id TEXT NOT NULL,
                    task_id TEXT,
                    valid_from TEXT,
                    valid_until TEXT,
                    status TEXT NOT NULL CHECK(status IN (
                        'UNKNOWN','OBSERVED','SUPPORTED','CONTRADICTED',
                        'CONFLICTED','VERIFIED','STALE','REVOKED'
                    )),
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS claim_history (
                    history_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    claim_id TEXT NOT NULL REFERENCES claims(claim_id),
                    previous_status TEXT,
                    new_status TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    evidence_refs_json TEXT NOT NULL,
                    validation_ref TEXT,
                    validator_id TEXT,
                    occurred_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS claim_relations (
                    relation_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_claim_id TEXT NOT NULL REFERENCES claims(claim_id),
                    target_claim_id TEXT NOT NULL REFERENCES claims(claim_id),
                    relation_type TEXT NOT NULL CHECK(relation_type IN (
                        'SUPPORTS','CONTRADICTS','REFINES','SUPERSEDES','DEPENDS_ON'
                    )),
                    actor_id TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(source_claim_id, target_claim_id, relation_type),
                    CHECK(source_claim_id <> target_claim_id)
                );

                CREATE INDEX IF NOT EXISTS idx_claim_history_claim
                ON claim_history(claim_id, history_id);

                CREATE INDEX IF NOT EXISTS idx_claim_relations_source
                ON claim_relations(source_claim_id);

                CREATE TRIGGER IF NOT EXISTS trg_claim_history_no_update
                BEFORE UPDATE ON claim_history
                BEGIN
                    SELECT RAISE(ABORT, 'claim_history is append-only: UPDATE is forbidden');
                END;

                CREATE TRIGGER IF NOT EXISTS trg_claim_history_no_delete
                BEFORE DELETE ON claim_history
                BEGIN
                    SELECT RAISE(ABORT, 'claim_history is append-only: DELETE is forbidden');
                END;
            """)

    @staticmethod
    def _json(value) -> str:
        return json.dumps(value, ensure_ascii=False, sort_keys=True)

    def create_claim(
        self,
        claim_text: str,
        *,
        claim_type: str,
        scope: str,
        issuer_id: str,
        task_id: Optional[str] = None,
        valid_from: Optional[str] = None,
        valid_until: Optional[str] = None,
        status: EpistemicStatus = EpistemicStatus.UNKNOWN,
        metadata: Optional[dict] = None,
        actor_id: Optional[str] = None,
        reason: str = "Initial claim registration",
    ) -> str:
        if not all(isinstance(v, str) and v.strip() for v in
                   (claim_text, claim_type, scope, issuer_id, reason)):
            raise ValueError("claim_text, claim_type, scope, issuer_id and reason are required")

        status = EpistemicStatus(status)
        if status not in {EpistemicStatus.UNKNOWN, EpistemicStatus.OBSERVED}:
            raise InvalidTransition("claims may initially be UNKNOWN or OBSERVED only")

        created_at = self._timestamp()
        valid_from = self._timestamp(valid_from) if valid_from else None
        valid_until = self._timestamp(valid_until) if valid_until else None
        if valid_from and valid_until and valid_from >= valid_until:
            raise ValueError("valid_from must be earlier than valid_until")

        identity = {
            "claim_text": " ".join(claim_text.split()),
            "claim_type": claim_type.strip(),
            "scope": scope.strip(),
            "issuer_id": issuer_id.strip(),
            "task_id": task_id,
            "valid_from": valid_from,
            "valid_until": valid_until,
        }
        claim_id = str(uuid.uuid5(NAMESPACE, self._json(identity)))
        actor_id = actor_id or issuer_id

        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT claim_id FROM claims WHERE claim_id = ?", (claim_id,)
            ).fetchone()
            if existing:
                return claim_id

            db.execute("""
                INSERT INTO claims (
                    claim_id, claim_text, claim_type, scope, issuer_id, task_id,
                    valid_from, valid_until, status, metadata_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                claim_id, claim_text, claim_type, scope, issuer_id, task_id,
                valid_from, valid_until, status.value, self._json(metadata or {}),
                created_at, created_at
            ))
            db.execute("""
                INSERT INTO claim_history (
                    claim_id, previous_status, new_status, actor_id, reason,
                    evidence_refs_json, occurred_at
                ) VALUES (?, NULL, ?, ?, ?, '[]', ?)
            """, (claim_id, status.value, actor_id, reason, created_at))
        return claim_id

    def transition(
        self,
        claim_id: str,
        new_status: EpistemicStatus,
        *,
        actor_id: str,
        reason: str,
        evidence_refs: Optional[list[str]] = None,
        validation_ref: Optional[str] = None,
        validator_id: Optional[str] = None,
        occurred_at: Optional[str] = None,
    ):
        new_status = EpistemicStatus(new_status)
        if not actor_id.strip() or not reason.strip():
            raise ValueError("actor_id and reason are required")

        timestamp = self._timestamp(occurred_at)
        evidence_refs = evidence_refs or []
        if not isinstance(evidence_refs, list) or not all(
            isinstance(ref, str) and ref.strip() for ref in evidence_refs
        ):
            raise ValueError("evidence_refs must be a list of non-empty strings")

        if new_status == EpistemicStatus.VERIFIED:
            if not validation_ref or not validator_id:
                raise InvalidTransition(
                    "VERIFIED requires externally supplied validation_ref and validator_id"
                )
            if not validation_ref.strip() or not validator_id.strip():
                raise ValueError("validation_ref and validator_id must be non-empty")

        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT status FROM claims WHERE claim_id = ?", (claim_id,)
            ).fetchone()
            if row is None:
                raise ClaimEngineError("claim not found")

            previous = row["status"]
            if new_status.value not in self.TRANSITIONS[previous]:
                raise InvalidTransition(f"{previous} -> {new_status.value} is not allowed")

            db.execute(
                "UPDATE claims SET status = ?, updated_at = ? WHERE claim_id = ?",
                (new_status.value, timestamp, claim_id)
            )
            db.execute("""
                INSERT INTO claim_history (
                    claim_id, previous_status, new_status, actor_id, reason,
                    evidence_refs_json, validation_ref, validator_id, occurred_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                claim_id, previous, new_status.value, actor_id, reason,
                self._json(evidence_refs), validation_ref, validator_id, timestamp
            ))

    def add_relation(
        self,
        source_claim_id: str,
        target_claim_id: str,
        relation_type: ClaimRelation,
        *,
        actor_id: str,
        reason: str,
    ):
        relation_type = ClaimRelation(relation_type)
        if source_claim_id == target_claim_id:
            raise ValueError("a claim cannot be related to itself")
        if not actor_id.strip() or not reason.strip():
            raise ValueError("actor_id and reason are required")

        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            for claim_id in (source_claim_id, target_claim_id):
                if db.execute(
                    "SELECT 1 FROM claims WHERE claim_id = ?", (claim_id,)
                ).fetchone() is None:
                    raise ClaimEngineError(f"claim not found: {claim_id}")
            db.execute("""
                INSERT INTO claim_relations (
                    source_claim_id, target_claim_id, relation_type,
                    actor_id, reason, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
            """, (
                source_claim_id, target_claim_id, relation_type.value,
                actor_id, reason, self._timestamp()
            ))

    def get_claim(self, claim_id: str) -> Optional[dict]:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM claims WHERE claim_id = ?", (claim_id,)
            ).fetchone()
            if row is None:
                return None
            result = dict(row)
            result["metadata"] = json.loads(result.pop("metadata_json"))
            return result

    def get_history(self, claim_id: str) -> list[dict]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM claim_history WHERE claim_id = ? ORDER BY history_id",
                (claim_id,)
            ).fetchall()
            return [dict(row) for row in rows]

    def get_relations(self, claim_id: str) -> list[dict]:
        with self._connect() as db:
            rows = db.execute("""
                SELECT * FROM claim_relations
                WHERE source_claim_id = ? OR target_claim_id = ?
                ORDER BY relation_id
            """, (claim_id, claim_id)).fetchall()
            return [dict(row) for row in rows]
