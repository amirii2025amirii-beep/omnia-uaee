"""Phase 81 (L8/P6): FederationEnvelope — secure receipt/policy sharing skeleton.

Trust properties:
- Export is fail-closed: the source ledger must FIRST attest clean via the
  Phase 80 IndependentAttestator (out-of-band verification); an unattested
  ledger is NEVER exported (ValueError EXPORT_BLOCKED_SOURCE_NOT_ATTESTED).
- The envelope carries the raw receipt rows plus an optional policy snapshot
  and the attestation report, and is itself signed with the sender's
  ReceiptSigner over the canonical digest of the unsigned envelope.
- Import is fail-closed and NEVER trusts the embedded attestation report:
  the receiver re-derives every receipt hash, re-walks the chain, re-verifies
  every receipt signature with the sender's key, verifies the envelope
  signature, and — when a peer ledger path is given — persists the rows and
  re-attests the peer ledger with its own IndependentAttestator (L9 applied
  at the federation boundary).  Any anomaly yields REJECTED with reasons,
  never an exception.
- Transport-agnostic: the envelope is a plain JSON-able dict (no network in
  this skeleton).  Foreign receipts go into a SEPARATE peer ledger — a
  foreign chain is never spliced into the receiver's own receipt chain.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from omnia_dev_engine.trust_core_v1.independent_attestator import IndependentAttestator
from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner

FEDERATION_ENVELOPE_VERSION = "omnia-federation-v1"
KIND_RECEIPT_AND_POLICY_SNAPSHOT = "RECEIPT_AND_POLICY_SNAPSHOT"

_PEER_SCHEMA = """
CREATE TABLE IF NOT EXISTS receipts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    execution_id TEXT NOT NULL,
    authorization_id TEXT NOT NULL,
    executor_kind TEXT NOT NULL,
    status TEXT NOT NULL,
    requested_at TEXT NOT NULL,
    executed_at TEXT,
    input_digest TEXT NOT NULL,
    output_digest TEXT,
    error_note TEXT,
    prev_receipt_hash TEXT NOT NULL,
    receipt_hash TEXT NOT NULL UNIQUE,
    signature_alg TEXT NOT NULL DEFAULT '',
    signature TEXT NOT NULL DEFAULT '',
    stored_at TEXT NOT NULL
);
"""

_ROW_COLUMNS = (
    "execution_id, authorization_id, executor_kind, status, requested_at, "
    "executed_at, input_digest, output_digest, error_note, prev_receipt_hash, "
    "receipt_hash, signature_alg, signature"
)

_UNSIGNED_EXCLUDED = ("signature_alg", "signature")


def _canonical_digest(payload: dict[str, Any]) -> str:
    encoded = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class FederationExporter:
    """Packages an attested ledger slice (+ optional policy snapshot) for sharing."""

    def __init__(self, db_path: str | Path, signer: ReceiptSigner, sender_id: str,
                 policy_rules: list[dict[str, Any]] | None = None) -> None:
        if not isinstance(db_path, (str, Path)) or not str(db_path).strip():
            raise ValueError("db_path must be a non-empty string or Path")
        if not isinstance(signer, ReceiptSigner):
            raise ValueError("signer must be a ReceiptSigner")
        if not isinstance(sender_id, str) or not sender_id.strip():
            raise ValueError("sender_id must be a non-empty string")
        if policy_rules is not None and not (
            isinstance(policy_rules, list)
            and all(isinstance(r, dict) for r in policy_rules)
        ):
            raise ValueError("policy_rules must be a list of dicts")
        self._db_path = str(db_path)
        self._signer = signer
        self._sender_id = sender_id.strip()
        self._policy_rules = list(policy_rules or [])

    def export(self) -> dict[str, Any]:
        attestation = IndependentAttestator(self._db_path, self._signer).attest()
        if not attestation["attested"]:
            raise ValueError("EXPORT_BLOCKED_SOURCE_NOT_ATTESTED")
        rows = self._load_rows()
        envelope: dict[str, Any] = {
            "version": FEDERATION_ENVELOPE_VERSION,
            "kind": KIND_RECEIPT_AND_POLICY_SNAPSHOT,
            "sender_id": self._sender_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "receipt_rows": rows,
            "policy_rules": self._policy_rules,
            "attestation": attestation,
        }
        unsigned = {k: v for k, v in envelope.items() if k not in _UNSIGNED_EXCLUDED}
        alg, sig = self._signer.sign(_canonical_digest(unsigned))
        envelope["signature_alg"] = alg
        envelope["signature"] = sig
        return envelope

    def _load_rows(self) -> list[dict[str, Any]]:
        conn = sqlite3.connect(f"file:{self._db_path}?mode=ro", uri=True)
        try:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                f"SELECT {_ROW_COLUMNS} FROM receipts ORDER BY id"
            )
            return [dict(r) for r in cursor.fetchall()]
        finally:
            conn.close()


class FederationImporter:
    """Verifies a federation envelope from outside the sender's trust path."""

    def __init__(self, signer: ReceiptSigner, peer_db_path: str | Path | None = None) -> None:
        if not isinstance(signer, ReceiptSigner):
            raise ValueError("signer must be a ReceiptSigner")
        if peer_db_path is not None and (
            not isinstance(peer_db_path, (str, Path)) or not str(peer_db_path).strip()
        ):
            raise ValueError("peer_db_path must be a non-empty string or Path")
        self._signer = signer
        self._peer_db_path = str(peer_db_path) if peer_db_path else None

    def import_envelope(self, envelope: Any) -> dict[str, Any]:
        result: dict[str, Any] = {
            "status": "REJECTED",
            "reasons": [],
            "receipt_count": 0,
            "peer_attestation": None,
        }

        def reject(reason: str) -> dict[str, Any]:
            result["reasons"].append(reason)
            return result

        if not isinstance(envelope, dict):
            return reject("ENVELOPE_MUST_BE_DICT")
        if envelope.get("version") != FEDERATION_ENVELOPE_VERSION:
            return reject("UNSUPPORTED_VERSION")
        if envelope.get("kind") != KIND_RECEIPT_AND_POLICY_SNAPSHOT:
            return reject("UNKNOWN_KIND")
        if not isinstance(envelope.get("sender_id"), str) or not envelope["sender_id"].strip():
            return reject("MISSING_SENDER_ID")
        rows = envelope.get("receipt_rows")
        if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
            return reject("BAD_RECEIPT_ROWS")
        rules = envelope.get("policy_rules")
        if not isinstance(rules, list) or any(not isinstance(r, dict) for r in rules):
            return reject("BAD_POLICY_RULES")

        unsigned = {k: v for k, v in envelope.items() if k not in _UNSIGNED_EXCLUDED}
        if not self._signer.verify(
            _canonical_digest(unsigned),
            envelope.get("signature_alg", ""),
            envelope.get("signature", ""),
        ):
            return reject("ENVELOPE_SIGNATURE_INVALID")

        prev_hash = ""
        for row in rows:
            payload = {
                "execution_id": row.get("execution_id"),
                "authorization_id": row.get("authorization_id"),
                "executor_kind": row.get("executor_kind"),
                "status": row.get("status"),
                "requested_at": row.get("requested_at"),
                "executed_at": row.get("executed_at"),
                "input_digest": row.get("input_digest"),
                "output_digest": row.get("output_digest"),
                "error_note": row.get("error_note"),
                "prev_receipt_hash": row.get("prev_receipt_hash"),
            }
            computed = _canonical_digest(payload)
            if computed != row.get("receipt_hash"):
                result["reasons"].append("RECEIPT_HASH_MISMATCH")
            if row.get("prev_receipt_hash") != prev_hash:
                result["reasons"].append("CHAIN_LINK_BROKEN")
            if not self._signer.verify(
                row.get("receipt_hash", ""),
                row.get("signature_alg", ""),
                row.get("signature", ""),
            ):
                result["reasons"].append("RECEIPT_SIGNATURE_INVALID")
            prev_hash = row.get("receipt_hash", "")
        if result["reasons"]:
            return result

        result["receipt_count"] = len(rows)
        if self._peer_db_path is not None:
            self._persist(rows)
            peer_att = IndependentAttestator(self._peer_db_path, self._signer).attest()
            result["peer_attestation"] = peer_att
            if not peer_att["attested"]:
                result["reasons"].append("PEER_LEDGER_NOT_ATTESTED")
                return result
        result["status"] = "ACCEPTED"
        return result

    def _persist(self, rows: list[dict[str, Any]]) -> None:
        Path(self._peer_db_path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self._peer_db_path)
        try:
            conn.execute(_PEER_SCHEMA)
            conn.execute("DELETE FROM receipts")
            for row in rows:
                conn.execute(
                    f"INSERT INTO receipts ({_ROW_COLUMNS}, stored_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    tuple(row.get(c) for c in _ROW_COLUMNS.split(", "))
                    + (datetime.now(timezone.utc).isoformat(),),
                )
            conn.commit()
        finally:
            conn.close()
