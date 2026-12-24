"""OMNIA Phase 93 — governed Progress Ledger (Magentic hybrid).

Microsoft's Magentic architecture keeps an outer-loop Task Ledger and an
inner-loop Progress Ledger, and re-plans whenever the progress ledger says
the team is stalled.  The missing piece for a trust-governed system is that
Magentic's ledgers are plain in-memory scratchpads: nothing is signed,
nothing is tamper-evident, and the re-plan loop is unbounded.

This module keeps the useful two-ledger idea and adds OMNIA's law:

- every progress entry is hash-chained (GENESIS -> prev_hash) and
  HMAC-signed by the device ReceiptSigner;
- every cycle is opened with a snapshot digest of the task ledger, so
  mid-cycle drift is detectable;
- re-planning is a first-class, budgeted event: after
  max_replans_per_cycle replans the ledger refuses with REPLAN_BUDGET_EXHAUSTED
  and the only remaining paths are human ones (close the cycle, or open a
  new one).  The loop can never spin forever, silently;
- the model (or any automated actor) may only append STEP and REPLAN
  entries.  Opening and completing cycles are governance actions.

Stdlib-only.  Fail-closed everywhere.
"""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner
from omnia_dev_engine.trust_core_v1.universal_data_model import (
    canonical_digest,
)

PROGRESS_LEDGER_VERSION = "omnia-progress-ledger-v1"

ENTRY_CYCLE_START = "CYCLE_START"
ENTRY_STEP = "STEP"
ENTRY_REPLAN = "REPLAN"
ENTRY_CYCLE_COMPLETE = "CYCLE_COMPLETE"

_GENESIS = "0" * 64


class ProgressLedgerError(Exception):
    """Fail-closed violation of the progress-ledger contract."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _is_digest(value: Any) -> bool:
    return (isinstance(value, str) and len(value) == 64
            and all(c in "0123456789abcdef" for c in value))


@dataclass(frozen=True)
class ProgressEntry:
    """One signed, hash-chained progress-ledger entry."""

    entry_id: str
    entry_type: str   # CYCLE_START | STEP | REPLAN | CYCLE_COMPLETE
    cycle_id: str
    data: dict[str, Any]
    prev_hash: str
    entry_hash: str
    signature_alg: str
    signature: str
    recorded_at: str

    def payload(self) -> dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "entry_type": self.entry_type,
            "cycle_id": self.cycle_id,
            "data": self.data,
            "prev_hash": self.prev_hash,
            "recorded_at": self.recorded_at,
        }

    def compute_hash(self) -> str:
        return canonical_digest(self.payload())


class ProgressLedger:
    """Append-only, signed, hash-chained ledger of orchestration cycles."""

    def __init__(self, db_path: str, signer: ReceiptSigner, *,
                 max_replans_per_cycle: int = 3) -> None:
        if not isinstance(db_path, str) or not db_path.strip():
            raise ValueError("db_path must be a non-empty string")
        if not isinstance(signer, ReceiptSigner):
            raise ValueError("signer must be a ReceiptSigner")
        if int(max_replans_per_cycle) < 1:
            raise ValueError("MAX_REPLANS_MUST_BE_POSITIVE")
        self._signer = signer
        self._max_replans = int(max_replans_per_cycle)
        parent = os.path.dirname(os.path.abspath(db_path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        self._db = sqlite3.connect(db_path)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS pl_entries ("
            "seq INTEGER PRIMARY KEY AUTOINCREMENT,"
            "entry_id TEXT UNIQUE NOT NULL,"
            "entry_type TEXT NOT NULL,"
            "cycle_id TEXT NOT NULL,"
            "payload_json TEXT NOT NULL,"
            "prev_hash TEXT NOT NULL,"
            "entry_hash TEXT UNIQUE NOT NULL,"
            "signature_alg TEXT NOT NULL,"
            "signature TEXT NOT NULL,"
            "recorded_at TEXT NOT NULL)")
        self._db.commit()

    # ---- append (the ONLY write path) ------------------------------------

    def _append(self, entry_type: str, cycle_id: str,
                data: dict[str, Any]) -> ProgressEntry:
        prev = self._last_hash()
        entry_id = uuid.uuid4().hex
        rec_at = _now()
        staged = ProgressEntry(
            entry_id=entry_id, entry_type=entry_type, cycle_id=cycle_id,
            data=data, prev_hash=prev, entry_hash="",
            signature_alg="", signature="", recorded_at=rec_at)
        h = staged.compute_hash()
        alg, sig = self._signer.sign(h)
        self._db.execute(
            "INSERT INTO pl_entries (entry_id, entry_type, cycle_id,"
            " payload_json, prev_hash, entry_hash, signature_alg,"
            " signature, recorded_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (entry_id, entry_type, cycle_id,
             json.dumps(data, sort_keys=True, ensure_ascii=False,
                        separators=(",", ":")),
             prev, h, alg, sig, rec_at))
        self._db.commit()
        return ProgressEntry(
            entry_id=entry_id, entry_type=entry_type, cycle_id=cycle_id,
            data=data, prev_hash=prev, entry_hash=h,
            signature_alg=alg, signature=sig, recorded_at=rec_at)

    def _last_hash(self) -> str:
        row = self._db.execute(
            "SELECT entry_hash FROM pl_entries"
            " ORDER BY seq DESC LIMIT 1").fetchone()
        return row[0] if row else _GENESIS

    # ---- cycle lifecycle --------------------------------------------------

    def begin_cycle(self, cycle_id: str, task_digest: str,
                    objective: str) -> ProgressEntry:
        if not isinstance(cycle_id, str) or not cycle_id.strip():
            raise ProgressLedgerError("CYCLE_ID_INVALID")
        if not _is_digest(task_digest):
            raise ProgressLedgerError("TASK_DIGEST_INVALID")
        if not isinstance(objective, str) or not objective.strip():
            raise ProgressLedgerError("OBJECTIVE_EMPTY")
        if self.cycle_state(cycle_id)["status"] != "UNKNOWN":
            raise ProgressLedgerError("CYCLE_ID_ALREADY_USED")
        data = {"task_digest": task_digest,
                "objective": objective}
        return self._append(ENTRY_CYCLE_START, cycle_id, data)

    def record_step(self, cycle_id: str, description: str,
                    receipt_ref: str = "") -> ProgressEntry:
        if not isinstance(description, str) or not description.strip():
            raise ProgressLedgerError("STEP_DESCRIPTION_EMPTY")
        if self.cycle_state(cycle_id)["status"] != "OPEN":
            raise ProgressLedgerError("CYCLE_NOT_OPEN")
        data = {"description": description,
                "receipt_ref": str(receipt_ref or "")}
        return self._append(ENTRY_STEP, cycle_id, data)

    def replan_count(self, cycle_id: str) -> int:
        row = self._db.execute(
            "SELECT COUNT(*) FROM pl_entries WHERE entry_type = ?"
            " AND cycle_id = ?", (ENTRY_REPLAN, cycle_id)).fetchone()
        return int(row[0])

    def request_replan(self, cycle_id: str, reason: str) -> ProgressEntry:
        if not isinstance(reason, str) or not reason.strip():
            raise ProgressLedgerError("REPLAN_REASON_REQUIRED")
        if self.cycle_state(cycle_id)["status"] != "OPEN":
            raise ProgressLedgerError("CYCLE_NOT_OPEN")
        if self.replan_count(cycle_id) >= self._max_replans:
            raise ProgressLedgerError("REPLAN_BUDGET_EXHAUSTED")
        data = {"reason": reason,
                "replan_index": self.replan_count(cycle_id) + 1,
                "max_replans": self._max_replans}
        return self._append(ENTRY_REPLAN, cycle_id, data)

    def complete_cycle(self, cycle_id: str, summary: str) -> ProgressEntry:
        if not isinstance(summary, str) or not summary.strip():
            raise ProgressLedgerError("SUMMARY_REQUIRED")
        if self.cycle_state(cycle_id)["status"] != "OPEN":
            raise ProgressLedgerError("CYCLE_NOT_OPEN")
        data = {"summary": summary,
                "steps": self.cycle_state(cycle_id)["steps"],
                "replans": self.cycle_state(cycle_id)["replans"]}
        return self._append(ENTRY_CYCLE_COMPLETE, cycle_id, data)

    # ---- verification -----------------------------------------------------

    def verify_chain(self) -> dict[str, Any]:
        rows = self._db.execute(
            "SELECT entry_id, entry_type, cycle_id, payload_json,"
            " prev_hash, entry_hash, signature_alg, signature,"
            " recorded_at FROM pl_entries ORDER BY seq").fetchall()
        prev = _GENESIS
        for i, (eid, etype, cid, pj, ph, h, alg, sig, rat) in enumerate(
                rows):
            staged = ProgressEntry(
                entry_id=eid, entry_type=etype, cycle_id=cid,
                data=json.loads(pj), prev_hash=ph, entry_hash=h,
                signature_alg=alg, signature=sig, recorded_at=rat)
            if staged.compute_hash() != h:
                return {"valid": False, "entries": len(rows),
                        "broken_at": i, "reason": "HASH_MISMATCH"}
            if ph != prev:
                return {"valid": False, "entries": len(rows),
                        "broken_at": i, "reason": "CHAIN_BREAK"}
            if not self._signer.verify(h, alg, sig):
                return {"valid": False, "entries": len(rows),
                        "broken_at": i, "reason": "SIGNATURE_INVALID"}
            prev = h
        return {"valid": True, "entries": len(rows),
                "broken_at": None, "reason": None}

    # ---- queries (read-only) ----------------------------------------------

    def _rows_to_dicts(self, rows: list) -> list[dict[str, Any]]:
        out = []
        for (eid, etype, cid, pj, ph, h, alg, sig, rat) in rows:
            out.append({"entry_id": eid, "entry_type": etype,
                        "cycle_id": cid, "data": json.loads(pj),
                        "prev_hash": ph, "entry_hash": h,
                        "signature_alg": alg, "signature": sig,
                        "recorded_at": rat})
        return out

    _SELECT = ("SELECT entry_id, entry_type, cycle_id, payload_json,"
               " prev_hash, entry_hash, signature_alg, signature,"
               " recorded_at FROM pl_entries")

    def entries(self, cycle_id: str = "") -> list[dict[str, Any]]:
        q = self._SELECT
        args: list = []
        if cycle_id:
            q += " WHERE cycle_id = ?"
            args.append(cycle_id)
        q += " ORDER BY seq"
        return self._rows_to_dicts(
            self._db.execute(q, args).fetchall())

    def cycle_state(self, cycle_id: str) -> dict[str, Any]:
        rows = self._db.execute(
            self._SELECT + " WHERE cycle_id = ? ORDER BY seq",
            (cycle_id,)).fetchall()
        if not rows:
            return {"cycle_id": cycle_id, "status": "UNKNOWN",
                    "steps": 0, "replans": 0,
                    "task_digest": "", "last_entry_hash": ""}
        status = "OPEN"
        task_digest = ""
        steps = 0
        replans = 0
        for (_, etype, _, pj, _, h, _, _, _) in rows:
            data = json.loads(pj)
            if etype == ENTRY_CYCLE_START:
                task_digest = data["task_digest"]
            elif etype == ENTRY_STEP:
                steps += 1
            elif etype == ENTRY_REPLAN:
                replans += 1
            elif etype == ENTRY_CYCLE_COMPLETE:
                status = "CLOSED"
        return {"cycle_id": cycle_id, "status": status,
                "steps": steps, "replans": replans,
                "task_digest": task_digest,
                "last_entry_hash": rows[-1][5]}

    def stats(self) -> dict[str, int]:
        open_count = 0
        closed_count = 0
        steps = 0
        replans = 0
        for row in self._db.execute(
                "SELECT entry_type, cycle_id FROM pl_entries"):
            if row[0] == ENTRY_CYCLE_START:
                open_count += 1
            elif row[0] == ENTRY_STEP:
                steps += 1
            elif row[0] == ENTRY_REPLAN:
                replans += 1
            elif row[0] == ENTRY_CYCLE_COMPLETE:
                closed_count += 1
        return {"cycles_started": open_count,
                "cycles_closed": closed_count,
                "cycles_open": open_count - closed_count,
                "steps": steps, "replans": replans}
