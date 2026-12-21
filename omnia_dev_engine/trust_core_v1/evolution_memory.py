"""OMNIA Phase 90 — Evolution Memory.

Append-only, hash-chained, signed memory of self-evolution cycles and
the lessons drawn from them.  Every cycle outcome (COMPLETED or HALTED)
and every lesson is a signed, hash-chained entry; the chain is
re-verifiable at any time and any tampering is detected fail-closed.

Memory is the missing half of evolution: without it every cycle starts
from zero and repeats its failures.  With it, planning can consult
prior lessons, and auditors can replay what the system learned and why.

Fail-closed rules:
- a lesson must reference a recorded cycle (UNKNOWN_CYCLE otherwise)
- a cycle_id is recorded at most once (CYCLE_ALREADY_RECORDED)
- verify_chain() detects mutation of any recorded entry; readers get
  the verdict, never a silently cleaned view.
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

EVOLUTION_MEMORY_VERSION = "omnia-evolution-memory-v1"

ENTRY_CYCLE = "CYCLE"
ENTRY_LESSON = "LESSON"

OUTCOME_COMPLETED = "COMPLETED"
OUTCOME_HALTED = "HALTED"

LESSON_FAILURE = "FAILURE"
LESSON_SUCCESS = "SUCCESS"
LESSON_OBSERVATION = "OBSERVATION"

GENESIS = "0" * 64


class EvolutionMemoryError(Exception):
    """Fail-closed violation of the evolution-memory contract."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class MemoryEntry:
    """One signed, hash-chained memory entry (a cycle or a lesson)."""
    entry_id: str
    entry_type: str      # CYCLE or LESSON
    cycle_id: str        # owning cycle (== entry subject for CYCLE)
    data: dict[str, Any]  # type-specific payload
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


class EvolutionMemory:
    """Append-only, signed, hash-chained memory of evolution cycles."""

    def __init__(self, db_path: str, signer: ReceiptSigner) -> None:
        if not isinstance(db_path, str) or not db_path.strip():
            raise ValueError("db_path must be a non-empty string")
        if not isinstance(signer, ReceiptSigner):
            raise ValueError("signer must be a ReceiptSigner")
        self._signer = signer
        parent = os.path.dirname(os.path.abspath(db_path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        self._db = sqlite3.connect(db_path)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS em_entries ("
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

    # ---- append (the ONLY write path) -------------------------------------

    def _append(self, entry_type: str, cycle_id: str,
                data: dict[str, Any]) -> MemoryEntry:
        prev = self._last_hash()
        entry_id = uuid.uuid4().hex
        rec_at = _now()
        staged = MemoryEntry(
            entry_id=entry_id, entry_type=entry_type, cycle_id=cycle_id,
            data=data, prev_hash=prev, entry_hash="",
            signature_alg="", signature="", recorded_at=rec_at)
        h = staged.compute_hash()
        alg, sig = self._signer.sign(h)
        self._db.execute(
            "INSERT INTO em_entries (entry_id, entry_type, cycle_id,"
            " payload_json, prev_hash, entry_hash, signature_alg,"
            " signature, recorded_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (entry_id, entry_type, cycle_id,
             json.dumps(data, sort_keys=True, ensure_ascii=False,
                        separators=(",", ":")),
             prev, h, alg, sig, rec_at))
        self._db.commit()
        return MemoryEntry(
            entry_id=entry_id, entry_type=entry_type, cycle_id=cycle_id,
            data=data, prev_hash=prev, entry_hash=h,
            signature_alg=alg, signature=sig, recorded_at=rec_at)

    def _last_hash(self) -> str:
        row = self._db.execute(
            "SELECT entry_hash FROM em_entries"
            " ORDER BY seq DESC LIMIT 1").fetchone()
        return row[0] if row else GENESIS

    # ---- public recorders --------------------------------------------------

    def record_cycle(self, cycle_id: str, mode: str, outcome: str,
                     transition_count: int = 0, failed_stage: str = "",
                     fail_reason: str = "",
                     stage_digests: dict[str, str] | None = None,
                     receipt_count: int = 0,
                     chain_valid: bool = True) -> MemoryEntry:
        if not isinstance(cycle_id, str) or not cycle_id.strip():
            raise EvolutionMemoryError("CYCLE_ID_INVALID")
        if outcome not in (OUTCOME_COMPLETED, OUTCOME_HALTED):
            raise EvolutionMemoryError("OUTCOME_INVALID")
        if outcome == OUTCOME_HALTED and not fail_reason.strip():
            raise EvolutionMemoryError("HALT_REQUIRES_REASON")
        if self._cycle_exists(cycle_id):
            raise EvolutionMemoryError("CYCLE_ALREADY_RECORDED")
        if (not isinstance(transition_count, int)
                or transition_count < 0):
            raise EvolutionMemoryError("TRANSITION_COUNT_INVALID")
        digests = dict(stage_digests or {})
        if not all(isinstance(k, str) and isinstance(v, str)
                   for k, v in digests.items()):
            raise EvolutionMemoryError("STAGE_DIGESTS_INVALID")
        data = {"mode": mode, "outcome": outcome,
                "failed_stage": failed_stage, "fail_reason": fail_reason,
                "transition_count": transition_count,
                "stage_digests": digests, "receipt_count": receipt_count,
                "chain_valid": bool(chain_valid)}
        return self._append(ENTRY_CYCLE, cycle_id, data)

    def record_lesson(self, cycle_id: str, kind: str, text: str
                      ) -> MemoryEntry:
        if not self._cycle_exists(cycle_id):
            raise EvolutionMemoryError("UNKNOWN_CYCLE")
        if kind not in (LESSON_FAILURE, LESSON_SUCCESS,
                        LESSON_OBSERVATION):
            raise EvolutionMemoryError("LESSON_KIND_INVALID")
        if not isinstance(text, str) or not text.strip():
            raise EvolutionMemoryError("LESSON_TEXT_EMPTY")
        return self._append(ENTRY_LESSON, cycle_id,
                            {"kind": kind, "text": text})

    def _cycle_exists(self, cycle_id: str) -> bool:
        row = self._db.execute(
            "SELECT 1 FROM em_entries WHERE entry_type = ?"
            " AND cycle_id = ? LIMIT 1",
            (ENTRY_CYCLE, cycle_id)).fetchone()
        return row is not None

    # ---- verification ------------------------------------------------------

    def verify_chain(self) -> dict[str, Any]:
        rows = self._db.execute(
            "SELECT entry_id, entry_type, cycle_id, payload_json,"
            " prev_hash, entry_hash, signature_alg, signature,"
            " recorded_at FROM em_entries ORDER BY seq").fetchall()
        prev = GENESIS
        for i, (eid, etype, cyc, pj, ph, h, alg, sig, rat) in enumerate(
                rows):
            staged = MemoryEntry(
                entry_id=eid, entry_type=etype, cycle_id=cyc,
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
        return {"valid": True, "entries": len(rows), "broken_at": None,
                "reason": None}

    # ---- queries (read-only) -----------------------------------------------

    def _rows_to_dicts(self, rows: list) -> list[dict[str, Any]]:
        out = []
        for (eid, etype, cyc, pj, ph, h, alg, sig, rat) in rows:
            out.append({"entry_id": eid, "entry_type": etype,
                        "cycle_id": cyc, "data": json.loads(pj),
                        "prev_hash": ph, "entry_hash": h,
                        "signature_alg": alg, "signature": sig,
                        "recorded_at": rat})
        return out

    def cycles(self) -> list[dict[str, Any]]:
        rows = self._db.execute(
            "SELECT entry_id, entry_type, cycle_id, payload_json,"
            " prev_hash, entry_hash, signature_alg, signature,"
            " recorded_at FROM em_entries WHERE entry_type = ?"
            " ORDER BY seq", (ENTRY_CYCLE,)).fetchall()
        return self._rows_to_dicts(rows)

    def lessons(self, cycle_id: str = "", kind: str = "",
                limit: int = 0) -> list[dict[str, Any]]:
        q = ("SELECT entry_id, entry_type, cycle_id, payload_json,"
             " prev_hash, entry_hash, signature_alg, signature,"
             " recorded_at FROM em_entries WHERE entry_type = ?")
        args: list = [ENTRY_LESSON]
        if cycle_id:
            q += " AND cycle_id = ?"
            args.append(cycle_id)
        if kind:
            q += " AND json_extract(payload_json, '$.kind') = ?"
            args.append(kind)
        q += " ORDER BY seq DESC"
        if limit and limit > 0:
            q += " LIMIT ?"
            args.append(int(limit))
        rows = self._db.execute(q, args).fetchall()
        return self._rows_to_dicts(rows)

    def stats(self) -> dict[str, int]:
        cyc = self.cycles()
        completed = sum(1 for c in cyc
                        if c["data"]["outcome"] == OUTCOME_COMPLETED)
        halted = len(cyc) - completed
        les = self.lessons()
        return {"cycles": len(cyc), "completed": completed,
                "halted": halted, "lessons": len(les)}
