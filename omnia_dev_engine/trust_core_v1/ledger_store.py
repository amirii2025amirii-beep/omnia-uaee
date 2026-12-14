from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from omnia_dev_engine.trust_core_v1.execution_broker import ExecutionReceipt
from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner

_SCHEMA = """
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

_COLUMNS = (
    "execution_id, authorization_id, executor_kind, status, requested_at, "
    "executed_at, input_digest, output_digest, error_note, prev_receipt_hash, "
    "receipt_hash, signature_alg, signature"
)


class SQLiteLedger:
    """Append-only persistent ledger for execution receipts, tamper-evident via hash chain."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._conn = sqlite3.connect(str(db_path))
        self._conn.execute(_SCHEMA)
        self._conn.commit()

    def tail_receipt_hash(self) -> str:
        row = self._conn.execute(
            "SELECT receipt_hash FROM receipts ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return row[0] if row else ""

    def append_receipt(self, rec: ExecutionReceipt) -> None:
        if rec.prev_receipt_hash != self.tail_receipt_hash():
            raise ValueError("Receipt does not extend the persisted chain")
        self._conn.execute(
            f"INSERT INTO receipts ({_COLUMNS}, stored_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                rec.execution_id,
                rec.authorization_id,
                rec.executor_kind,
                rec.status,
                rec.requested_at,
                rec.executed_at,
                rec.input_digest,
                rec.output_digest,
                rec.error_note,
                rec.prev_receipt_hash,
                rec.receipt_hash,
                rec.signature_alg,
                rec.signature,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        self._conn.commit()

    def load_receipts(self) -> tuple[ExecutionReceipt, ...]:
        rows = self._conn.execute(
            f"SELECT {_COLUMNS} FROM receipts ORDER BY id"
        ).fetchall()
        recs: list[ExecutionReceipt] = []
        for r in rows:
            rec = ExecutionReceipt(
                execution_id=r[0],
                authorization_id=r[1],
                executor_kind=r[2],
                status=r[3],
                requested_at=r[4],
                executed_at=r[5],
                input_digest=r[6],
                output_digest=r[7],
                error_note=r[8],
                prev_receipt_hash=r[9],
                signature_alg=r[11],
                signature=r[12],
            )
            if rec.receipt_hash != r[10]:
                raise ValueError(f"Tampered ledger row detected: execution_id={r[0]}")
            recs.append(rec)
        return tuple(recs)

    def verify_chain(self) -> bool:
        prev = ""
        for rec in self.load_receipts():
            if rec.prev_receipt_hash != prev:
                return False
            prev = rec.receipt_hash
        return True

    def verify_signatures(self, signer: ReceiptSigner) -> bool:
        return all(
            signer.verify(rec.receipt_hash, rec.signature_alg, rec.signature)
            for rec in self.load_receipts()
        )

    def close(self) -> None:
        self._conn.close()
