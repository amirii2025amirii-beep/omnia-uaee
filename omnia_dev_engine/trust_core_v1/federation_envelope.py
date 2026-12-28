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
- Phase 95c (additive, back-compat): FederationImporter accepts an optional
  ``peer_keys`` mapping (sender_id -> ReceiptSigner). When provided, the
  envelope signature AND every receipt-row signature are verified with the
  SENDER's own signer from that registry (fail-closed: unknown sender ->
  PEER_KEY_UNKNOWN); without ``peer_keys`` the legacy behavior (verify with
  the importer's own signer) is unchanged. The peer-ledger re-attestation
  re-verifies the foreign row signatures with the SENDER's registered
  signer (rows are sender-signed); the re-derivation of hashes and chain
  links stays fully independent of any key.
- Phase 95c relay identity (additive, back-compat): the exporter may state
  ``receipt_signer_id`` (who signed the receipt rows) separately from
  ``sender_id`` (who relays the envelope), and may pass ``attest_signer``
  so the pre-export attestation of a FOREIGN slice verifies row signatures
  with the ORIGINAL sender's key. Envelopes without ``receipt_signer_id``
  default to the sender's own identity; importers without ``peer_keys``
  ignore the field entirely.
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
                 policy_rules: list[dict[str, Any]] | None = None,
                 attest_signer: ReceiptSigner | None = None,
                 receipt_signer_id: str | None = None) -> None:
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
        if attest_signer is not None and not isinstance(attest_signer, ReceiptSigner):
            raise ValueError("attest_signer must be a ReceiptSigner when given")
        if receipt_signer_id is not None and (
            not isinstance(receipt_signer_id, str) or not receipt_signer_id.strip()
        ):
            raise ValueError("receipt_signer_id must be a non-empty string when given")
        self._db_path = str(db_path)
        self._signer = signer
        self._sender_id = sender_id.strip()
        self._policy_rules = list(policy_rules or [])
        self._attest_signer = attest_signer if attest_signer is not None else signer
        self._receipt_signer_id = (
            receipt_signer_id.strip() if receipt_signer_id is not None
            else self._sender_id
        )

    def export(self) -> dict[str, Any]:
        # Phase 95c: a relay re-exporting a FOREIGN slice attests the row
        # signatures against the ORIGINAL sender's key (attest_signer);
        # hash/chain re-derivation stays key-independent either way.
        attestation = IndependentAttestator(self._db_path, self._attest_signer).attest()
        if not attestation["attested"]:
            raise ValueError("EXPORT_BLOCKED_SOURCE_NOT_ATTESTED")
        rows = self._load_rows()
        envelope: dict[str, Any] = {
            "version": FEDERATION_ENVELOPE_VERSION,
            "kind": KIND_RECEIPT_AND_POLICY_SNAPSHOT,
            "sender_id": self._sender_id,
            "receipt_signer_id": self._receipt_signer_id,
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

    def __init__(self, signer: ReceiptSigner, peer_db_path: str | Path | None = None,
                 peer_keys: dict[str, ReceiptSigner] | None = None) -> None:
        if not isinstance(signer, ReceiptSigner):
            raise ValueError("signer must be a ReceiptSigner")
        if peer_db_path is not None and (
            not isinstance(peer_db_path, (str, Path)) or not str(peer_db_path).strip()
        ):
            raise ValueError("peer_db_path must be a non-empty string or Path")
        if peer_keys is not None:
            if not isinstance(peer_keys, dict) or not peer_keys:
                raise ValueError("peer_keys must be a non-empty dict when given")
            for pid, psigner in peer_keys.items():
                if not isinstance(pid, str) or not pid.strip():
                    raise ValueError("peer_keys keys must be non-empty sender_id strings")
                if not isinstance(psigner, ReceiptSigner):
                    raise ValueError("peer_keys values must be ReceiptSigner instances")
        self._signer = signer
        self._peer_db_path = str(peer_db_path) if peer_db_path else None
        self._peer_keys = dict(peer_keys) if peer_keys is not None else None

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
        # Phase 95c: per-sender verification keys (independent node keys).
        # Default (no registry) keeps the legacy single-signer behavior.
        row_signer = sender_signer = self._signer
        if self._peer_keys is not None:
            sender_signer = self._peer_keys.get(envelope["sender_id"])
            if sender_signer is None:
                return reject("PEER_KEY_UNKNOWN")
            row_signer_id = envelope.get("receipt_signer_id") or envelope["sender_id"]
            row_signer = self._peer_keys.get(row_signer_id)
            if row_signer is None:
                return reject("PEER_KEY_UNKNOWN")
        rows = envelope.get("receipt_rows")
        if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
            return reject("BAD_RECEIPT_ROWS")
        rules = envelope.get("policy_rules")
        if not isinstance(rules, list) or any(not isinstance(r, dict) for r in rules):
            return reject("BAD_POLICY_RULES")

        unsigned = {k: v for k, v in envelope.items() if k not in _UNSIGNED_EXCLUDED}
        if not sender_signer.verify(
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
            if not row_signer.verify(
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
            # Phase 95c: foreign rows are sender-signed, so the peer-ledger
            # re-attestation verifies signatures with the ORIGINAL row
            # signer's key (hash/chain re-derivation remains key-independent).
            peer_att = IndependentAttestator(self._peer_db_path, row_signer).attest()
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
