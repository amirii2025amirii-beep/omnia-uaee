"""Phase 80 (L9): IndependentAttestator — out-of-band verification of the receipt ledger.

A component that did NOT participate in producing the receipts verifies the
ledger independently:

- it opens its OWN sqlite connection, read-only (``mode=ro``), directly on the
  ledger file, for the duration of a single ``attest()`` call, in the calling
  thread — the connection is never shared with the producer runtime nor reused
  across threads (the Phase 79c sqlite thread-affinity lesson, applied by
  design);
- it re-derives every receipt hash from the raw row payload, mirroring the
  producer's canonical serialization (sorted keys, compact separators,
  sha256) — WITHOUT importing the producer's hashing helper, so a producer
  defect cannot hide behind shared code;
- it re-walks the prev_receipt_hash chain link by link;
- it verifies every stored signature with its own ReceiptSigner (the
  attestation key), independently of the producer's signer;
- it is fail-closed: ANY anomaly — unreadable ledger, tampered payload,
  broken chain link, invalid signature, schema violation — becomes a recorded
  gap and forces ``attested=False``.  ``attest()`` never raises for ledger
  content problems; it only propagates construction-time misuse.

An empty ledger is vacuously intact (nothing to falsify): ``attested=True``
with ``receipt_count=0``.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner

ATTESTATOR_ID = "independent-attestator-v1"

_ALLOWED_STATUSES = ("EXECUTED", "BLOCKED_BY_GATE", "EXECUTION_FAILED")
_ALLOWED_KINDS = (
    "SIMULATED", "EVALUATION", "LOCAL_CMD", "MCP_CALL", "HTTP",
    "EVIDENCE", "MEMORY", "AGENT", "TASK",
)

_ROW_COLUMNS = (
    "id, execution_id, authorization_id, executor_kind, status, requested_at, "
    "executed_at, input_digest, output_digest, error_note, prev_receipt_hash, "
    "receipt_hash, signature_alg, signature"
)


def _canonical_digest(payload: dict[str, Any]) -> str:
    """Local mirror of the producer's canonical digest — deliberately NOT imported."""
    encoded = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class IndependentAttestator:
    """Verifies a receipt ledger from outside the production trust path (L9)."""

    def __init__(self, db_path: str | Path, signer: ReceiptSigner) -> None:
        if not isinstance(db_path, (str, Path)) or not str(db_path).strip():
            raise ValueError("db_path must be a non-empty string or Path")
        if not isinstance(signer, ReceiptSigner):
            raise ValueError("signer must be a ReceiptSigner")
        self._db_path = str(db_path)
        self._signer = signer

    def attest(self) -> dict[str, Any]:
        report: dict[str, Any] = {
            "attestator": ATTESTATOR_ID,
            "attested_at": datetime.now(timezone.utc).isoformat(),
            "db_path": self._db_path,
            "receipt_count": 0,
            "chain_valid": True,
            "hashes_valid": True,
            "signatures_valid": True,
            "gaps": [],
            "attested": False,
        }
        rows = self._load_rows(report)
        if not rows:
            if not report["gaps"]:
                report["attested"] = True  # empty ledger: vacuously intact
            return report
        report["receipt_count"] = len(rows)
        prev_hash = ""
        for row in rows:
            self._check_row(row, prev_hash, report)
            prev_hash = row["receipt_hash"]
        report["attested"] = bool(
            report["chain_valid"]
            and report["hashes_valid"]
            and report["signatures_valid"]
            and not report["gaps"]
        )
        return report

    def _load_rows(self, report: dict[str, Any]) -> list[dict[str, Any]]:
        try:
            conn = sqlite3.connect(f"file:{self._db_path}?mode=ro", uri=True)
            try:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(
                    f"SELECT {_ROW_COLUMNS} FROM receipts ORDER BY id"
                )
                return [dict(r) for r in cursor.fetchall()]
            finally:
                conn.close()
        except Exception as exc:
            report["gaps"].append({
                "code": "LEDGER_UNREADABLE",
                "detail": f"{type(exc).__name__}: {exc}",
            })
            report["chain_valid"] = False
            report["hashes_valid"] = False
            report["signatures_valid"] = False
            return []

    def _check_row(
        self, row: dict[str, Any], prev_hash: str, report: dict[str, Any]
    ) -> None:
        def gap(code: str, detail: str) -> None:
            report["gaps"].append({"code": code, "row": row["id"], "detail": detail})

        payload = {
            "execution_id": row["execution_id"],
            "authorization_id": row["authorization_id"],
            "executor_kind": row["executor_kind"],
            "status": row["status"],
            "requested_at": row["requested_at"],
            "executed_at": row["executed_at"],
            "input_digest": row["input_digest"],
            "output_digest": row["output_digest"],
            "error_note": row["error_note"],
            "prev_receipt_hash": row["prev_receipt_hash"],
        }
        computed = _canonical_digest(payload)
        if computed != row["receipt_hash"]:
            report["hashes_valid"] = False
            gap("RECEIPT_HASH_MISMATCH",
                f"computed={computed} stored={row['receipt_hash']}")

        if row["prev_receipt_hash"] != prev_hash:
            report["chain_valid"] = False
            gap("CHAIN_LINK_BROKEN",
                f"expected prev={prev_hash!r} found={row['prev_receipt_hash']!r}")

        status = row["status"]
        if status not in _ALLOWED_STATUSES:
            gap("UNKNOWN_STATUS", f"status={status!r}")
        kind = (row["executor_kind"] or "").strip().upper()
        if kind not in _ALLOWED_KINDS:
            gap("UNKNOWN_KIND", f"executor_kind={row['executor_kind']!r}")
        if status == "EXECUTED":
            if not (row["executed_at"] or "").strip():
                gap("MISSING_FIELD", "EXECUTED requires executed_at")
            if not (row["output_digest"] or "").strip():
                gap("MISSING_FIELD", "EXECUTED requires output_digest")
        elif status in ("BLOCKED_BY_GATE", "EXECUTION_FAILED"):
            if not (row["error_note"] or "").strip():
                gap("MISSING_FIELD", f"{status} requires error_note")

        if not self._signer.verify(
            row["receipt_hash"], row["signature_alg"], row["signature"]
        ):
            report["signatures_valid"] = False
            gap("SIGNATURE_INVALID", f"alg={row['signature_alg']!r}")
