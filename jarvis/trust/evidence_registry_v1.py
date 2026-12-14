from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Optional

DB_PATH = Path(__file__).resolve().parents[2] / "data" / "omnia_evidence_registry_v1.db"
NAMESPACE = uuid.UUID("7f3b6e24-2d91-4b5a-9e42-41d8c7b91007")


class EvidenceKind(str, Enum):
    TELEMETRY = "TELEMETRY"
    ARTIFACT = "ARTIFACT"
    DOCUMENT = "DOCUMENT"
    EXTERNAL_REF = "EXTERNAL_REF"
    ATTESTATION = "ATTESTATION"


class EvidenceLifecycleState(str, Enum):
    REGISTERED = "REGISTERED"
    SUPERSEDED = "SUPERSEDED"
    RETRACTED = "RETRACTED"


class EvidenceLinkStance(str, Enum):
    SUPPORTS = "SUPPORTS"
    CONTRADICTS = "CONTRADICTS"
    CONTEXTUALIZES = "CONTEXTUALIZES"
    VALIDATES_REF = "VALIDATES_REF"


class EvidenceRegistryError(Exception):
    pass


class EvidenceNotFound(EvidenceRegistryError):
    pass


class InvalidEvidenceTransition(EvidenceRegistryError):
    pass


class EvidenceRegistry:
    """Standalone registry for evidence records, history, and claim links."""

    LIFECYCLE_TRANSITIONS: dict[str, set[str]] = {
        "REGISTERED": {"SUPERSEDED", "RETRACTED"},
        "SUPERSEDED": {"RETRACTED"},
        "RETRACTED": set(),
    }

    def __init__(self, db_path: Optional[str | Path] = None) -> None:
        self.db_path = Path(db_path) if db_path else DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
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

    @classmethod
    def _validate_validity_range(
        cls,
        valid_from: Optional[str],
        valid_until: Optional[str],
    ) -> tuple[Optional[str], Optional[str]]:
        norm_from = cls._timestamp(valid_from) if valid_from is not None else None
        norm_until = cls._timestamp(valid_until) if valid_until is not None else None
        if norm_from is not None and norm_until is not None:
            if datetime.fromisoformat(norm_from) > datetime.fromisoformat(norm_until):
                raise ValueError("valid_from must not be later than valid_until")
        return norm_from, norm_until

    @staticmethod
    def _json(value: Any) -> str:
        return json.dumps(value if value is not None else {}, ensure_ascii=False, sort_keys=True)

    @staticmethod
    def deterministic_evidence_id(
        *,
        kind: EvidenceKind | str,
        source_uri: Optional[str],
        content_digest: Optional[str],
        issuer_id: str,
        scope: str,
        collected_at: str,
    ) -> str:
        kind_val = kind.value if isinstance(kind, EvidenceKind) else str(kind).strip()
        payload = "|".join([
            kind_val,
            (source_uri or "").strip(),
            (content_digest or "").strip().lower(),
            issuer_id.strip(),
            scope.strip(),
            collected_at.strip(),
        ])
        return str(uuid.uuid5(NAMESPACE, payload))

    def _initialize(self) -> None:
        with self._connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS evidence_records (
                    evidence_id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL CHECK(kind IN (
                        'TELEMETRY','ARTIFACT','DOCUMENT','EXTERNAL_REF','ATTESTATION'
                    )),
                    source_uri TEXT,
                    content_digest TEXT,
                    issuer_id TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    collected_at TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    valid_from TEXT,
                    valid_until TEXT,
                    lifecycle_state TEXT NOT NULL CHECK(lifecycle_state IN (
                        'REGISTERED','SUPERSEDED','RETRACTED'
                    )),
                    superseded_by_evidence_id TEXT,
                    metadata_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS evidence_history (
                    history_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    evidence_id TEXT NOT NULL REFERENCES evidence_records(evidence_id),
                    previous_state TEXT,
                    new_state TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    superseded_by_evidence_id TEXT,
                    metadata_json TEXT NOT NULL,
                    occurred_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS claim_evidence_links (
                    link_id TEXT PRIMARY KEY,
                    claim_id TEXT NOT NULL,
                    evidence_id TEXT NOT NULL REFERENCES evidence_records(evidence_id),
                    stance TEXT NOT NULL CHECK(stance IN (
                        'SUPPORTS','CONTRADICTS','CONTEXTUALIZES','VALIDATES_REF'
                    )),
                    actor_id TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    linked_at TEXT NOT NULL,
                    UNIQUE(claim_id, evidence_id, stance)
                );

                CREATE INDEX IF NOT EXISTS idx_evidence_history_id
                ON evidence_history(evidence_id, history_id);

                CREATE INDEX IF NOT EXISTS idx_claim_evidence_links_claim
                ON claim_evidence_links(claim_id);

                CREATE INDEX IF NOT EXISTS idx_claim_evidence_links_evidence
                ON claim_evidence_links(evidence_id);

                CREATE TRIGGER IF NOT EXISTS trg_evidence_history_no_update
                BEFORE UPDATE ON evidence_history
                BEGIN
                    SELECT RAISE(ABORT, 'evidence_history is append-only: UPDATE is forbidden');
                END;

                CREATE TRIGGER IF NOT EXISTS trg_evidence_history_no_delete
                BEFORE DELETE ON evidence_history
                BEGIN
                    SELECT RAISE(ABORT, 'evidence_history is append-only: DELETE is forbidden');
                END;
                """
            )

    def register_evidence(
        self,
        *,
        kind: EvidenceKind | str,
        issuer_id: str,
        scope: str,
        source_uri: Optional[str] = None,
        content_digest: Optional[str] = None,
        collected_at: Optional[str] = None,
        recorded_at: Optional[str] = None,
        valid_from: Optional[str] = None,
        valid_until: Optional[str] = None,
        reason: str = "Initial evidence registration",
        metadata: Optional[dict[str, Any]] = None,
    ) -> str:
        kind_enum = kind if isinstance(kind, EvidenceKind) else EvidenceKind(str(kind))
        if not issuer_id or not issuer_id.strip():
            raise ValueError("issuer_id must not be empty")
        if not scope or not scope.strip():
            raise ValueError("scope must not be empty")
        if not (source_uri and source_uri.strip()) and not (content_digest and content_digest.strip()):
            raise ValueError("either source_uri or content_digest must be provided")
        if not reason or not reason.strip():
            raise ValueError("reason must not be empty")

        norm_collected = self._timestamp(collected_at)
        norm_recorded = self._timestamp(recorded_at)
        norm_from, norm_until = self._validate_validity_range(valid_from, valid_until)

        evidence_id = self.deterministic_evidence_id(
            kind=kind_enum,
            source_uri=source_uri,
            content_digest=content_digest,
            issuer_id=issuer_id,
            scope=scope,
            collected_at=norm_collected,
        )
        initial_state = EvidenceLifecycleState.REGISTERED.value
        meta_json = self._json(metadata)

        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                existing = db.execute(
                    "SELECT evidence_id FROM evidence_records WHERE evidence_id = ?",
                    (evidence_id,),
                ).fetchone()
                if existing is not None:
                    db.execute("COMMIT")
                    return evidence_id

                db.execute(
                    """
                    INSERT INTO evidence_records (
                        evidence_id, kind, source_uri, content_digest, issuer_id,
                        scope, collected_at, recorded_at, valid_from, valid_until,
                        lifecycle_state, superseded_by_evidence_id, metadata_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?)
                    """,
                    (
                        evidence_id,
                        kind_enum.value,
                        source_uri.strip() if source_uri else None,
                        content_digest.strip().lower() if content_digest else None,
                        issuer_id.strip(),
                        scope.strip(),
                        norm_collected,
                        norm_recorded,
                        norm_from,
                        norm_until,
                        initial_state,
                        meta_json,
                    ),
                )
                db.execute(
                    """
                    INSERT INTO evidence_history (
                        evidence_id, previous_state, new_state, actor_id,
                        reason, superseded_by_evidence_id, metadata_json, occurred_at
                    ) VALUES (?, NULL, ?, ?, ?, NULL, ?, ?)
                    """,
                    (
                        evidence_id,
                        initial_state,
                        issuer_id.strip(),
                        reason.strip(),
                        meta_json,
                        norm_recorded,
                    ),
                )
                db.execute("COMMIT")
            except Exception:
                db.execute("ROLLBACK")
                raise

        return evidence_id

    def transition_state(
        self,
        evidence_id: str,
        new_state: EvidenceLifecycleState | str,
        *,
        actor_id: str,
        reason: str,
        superseded_by_evidence_id: Optional[str] = None,
        occurred_at: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> None:
        target_enum = (
            new_state
            if isinstance(new_state, EvidenceLifecycleState)
            else EvidenceLifecycleState(str(new_state))
        )
        if not actor_id or not actor_id.strip():
            raise ValueError("actor_id must not be empty")
        if not reason or not reason.strip():
            raise ValueError("reason must not be empty")
        if target_enum == EvidenceLifecycleState.SUPERSEDED and not superseded_by_evidence_id:
            raise ValueError("superseded_by_evidence_id is required when transitioning to SUPERSEDED")
        if superseded_by_evidence_id == evidence_id:
            raise ValueError("evidence cannot supersede itself")

        norm_occurred = self._timestamp(occurred_at)
        meta_json = self._json(metadata)

        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                row = db.execute(
                    """
                    SELECT evidence_id, lifecycle_state, superseded_by_evidence_id
                    FROM evidence_records WHERE evidence_id = ?
                    """,
                    (evidence_id,),
                ).fetchone()
                if row is None:
                    raise EvidenceNotFound(f"evidence not found: {evidence_id}")

                current_state = str(row["lifecycle_state"])
                allowed = self.LIFECYCLE_TRANSITIONS.get(current_state, set())
                if target_enum.value not in allowed:
                    raise InvalidEvidenceTransition(
                        f"cannot transition evidence from {current_state} to {target_enum.value}"
                    )

                next_superseded_by = (
                    superseded_by_evidence_id.strip()
                    if superseded_by_evidence_id
                    else row["superseded_by_evidence_id"]
                )

                db.execute(
                    """
                    UPDATE evidence_records
                    SET lifecycle_state = ?, superseded_by_evidence_id = ?
                    WHERE evidence_id = ?
                    """,
                    (target_enum.value, next_superseded_by, evidence_id),
                )
                db.execute(
                    """
                    INSERT INTO evidence_history (
                        evidence_id, previous_state, new_state, actor_id,
                        reason, superseded_by_evidence_id, metadata_json, occurred_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        evidence_id,
                        current_state,
                        target_enum.value,
                        actor_id.strip(),
                        reason.strip(),
                        next_superseded_by,
                        meta_json,
                        norm_occurred,
                    ),
                )
                db.execute("COMMIT")
            except Exception:
                db.execute("ROLLBACK")
                raise

    def link_to_claim(
        self,
        *,
        claim_id: str,
        evidence_id: str,
        stance: EvidenceLinkStance | str,
        actor_id: str,
        reason: str,
        linked_at: Optional[str] = None,
    ) -> str:
        stance_enum = (
            stance if isinstance(stance, EvidenceLinkStance) else EvidenceLinkStance(str(stance))
        )
        if not claim_id or not claim_id.strip():
            raise ValueError("claim_id must not be empty")
        if not actor_id or not actor_id.strip():
            raise ValueError("actor_id must not be empty")
        if not reason or not reason.strip():
            raise ValueError("reason must not be empty")

        norm_linked = self._timestamp(linked_at)
        link_id = str(
            uuid.uuid5(
                NAMESPACE,
                f"link|{claim_id.strip()}|{evidence_id.strip()}|{stance_enum.value}",
            )
        )

        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                ev = db.execute(
                    "SELECT evidence_id FROM evidence_records WHERE evidence_id = ?",
                    (evidence_id,),
                ).fetchone()
                if ev is None:
                    raise EvidenceNotFound(f"evidence not found: {evidence_id}")

                db.execute(
                    """
                    INSERT INTO claim_evidence_links (
                        link_id, claim_id, evidence_id, stance, actor_id, reason, linked_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        link_id,
                        claim_id.strip(),
                        evidence_id,
                        stance_enum.value,
                        actor_id.strip(),
                        reason.strip(),
                        norm_linked,
                    ),
                )
                db.execute("COMMIT")
            except Exception:
                db.execute("ROLLBACK")
                raise

        return link_id

    def get_evidence(self, evidence_id: str) -> Optional[dict[str, Any]]:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM evidence_records WHERE evidence_id = ?",
                (evidence_id,),
            ).fetchone()
            return dict(row) if row is not None else None

    def get_history(self, evidence_id: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM evidence_history WHERE evidence_id = ? ORDER BY history_id ASC",
                (evidence_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_links_for_claim(self, claim_id: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                """
                SELECT * FROM claim_evidence_links
                WHERE claim_id = ?
                ORDER BY linked_at ASC, link_id ASC
                """,
                (claim_id,),
            ).fetchall()
            return [dict(r) for r in rows]
