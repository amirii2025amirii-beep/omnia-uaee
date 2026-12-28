#!/usr/bin/env bash
# 034 (self-contained): Intent Ledger implementation (Phase 100, additive):
# NEW module omnia_dev_engine/trust_core_v1/intent_ledger.py
# (39b8cff0) - append-only, hash-chained, ReceiptSigner-signed
# GOALS.json ledger with the fail-closed status machine, 0600 storage,
# no-self-service rule, tamper detection; plus behavioral tests
# tests/test_intent_ledger.py (0a962435, 8 tests). No existing
# module is modified (BCP-safe). Checksum-gated, fail-closed,
# idempotent. Constants embedded (94N-fix).
M="omnia_dev_engine/trust_core_v1/intent_ledger.py"
T="tests/test_intent_ledger.py"
M_SHA="39b8cff0a18a64a5e8c44bcb098a554bd6b164f80180a3642e8ba8efca4dcdce"
T_SHA="0a9624357bfbcceaec3153cdcd0566ba5fba14a6ca76256bf5227c3050838c07"
if [ -f "$M" ] && [ -f "$T" ]; then echo "034_ALREADY_PRESENT"; exit 0; fi
if [ -f "$M" ] || [ -f "$T" ]; then echo "034_PARTIAL_STATE_FAIL_STOP"; exit 1; fi
mkdir -p omnia_dev_engine/trust_core_v1 tests
cat > "$M.new" <<'IL34MOD'
"""OMNIA Phase 100 - Intent Ledger (the gated GOALS.json ledger).

The vision corpus (queue steps 025-032) demands Intent-to-Reality, but
until now nothing in the engine records the HUMAN goal that authorizes
machine work: task registries, progress ledgers and cycle engines all
govern what the system DOES; nothing governed WHY it is allowed to want
it.  The Intent Ledger closes that gap as a first-class, fail-closed
record of human intents:

- storage is ONE device-local JSON file (GOALS.json), enforced 0600
  like the signing key (IntentLedgerError LEDGER_FILE_BAD_MODE);
- every entry is hash-chained (GENESIS -> prev_hash) and signed by the
  device ReceiptSigner (HMAC or Ed25519, same contract as receipts);
- the status machine is fail-closed:
  PROPOSED -> APPROVED -> DELEGATED -> ACHIEVED | BLOCKED,
  with REJECTED (from PROPOSED/APPROVED) and REVOKED (from any
  non-terminal state) as terminal human gates;
- the system can NEVER self-serve a transition: an intent proposed by
  the system author ("system") can only be moved forward by an actor
  that is NOT "system" (INTENT_SELF_TRANSITION_FAIL); every transition
  beyond PROPOSED requires a non-empty actor string;
- the goal statement is stored verbatim (it is the human's own device)
  plus its sha256 statement_digest, so receipts and evidence can
  reference the intent without copying the text into logs;
- verify() recomputes the full chain, every digest and every signature
  and FAILS CLOSED on the first broken link.

Stdlib-only.  One-way import receipt_signing.  Additive: no existing
module is modified.  Delegation automation (system-driven DELEGATED)
is deliberately NOT in v1 - it is gated future work.  R2 stays open.
"""

from __future__ import annotations

import json
import os
import stat
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner
from omnia_dev_engine.trust_core_v1.universal_data_model import (
    canonical_digest,
)

INTENT_LEDGER_VERSION = "omnia-intent-ledger-v1"

STATUS_PROPOSED = "PROPOSED"
STATUS_APPROVED = "APPROVED"
STATUS_DELEGATED = "DELEGATED"
STATUS_ACHIEVED = "ACHIEVED"
STATUS_BLOCKED = "BLOCKED"
STATUS_REJECTED = "REJECTED"
STATUS_REVOKED = "REVOKED"

SYSTEM_AUTHOR = "system"
TERMINAL_STATUSES = frozenset(
    {STATUS_ACHIEVED, STATUS_BLOCKED, STATUS_REJECTED, STATUS_REVOKED}
)

_GENESIS = "0" * 64

# status -> set of allowed source statuses (fail-closed transition table)
_TRANSITIONS = {
    STATUS_APPROVED: {STATUS_PROPOSED},
    STATUS_DELEGATED: {STATUS_APPROVED},
    STATUS_ACHIEVED: {STATUS_DELEGATED},
    STATUS_BLOCKED: {STATUS_DELEGATED},
    STATUS_REJECTED: {STATUS_PROPOSED, STATUS_APPROVED},
    STATUS_REVOKED: {
        STATUS_PROPOSED,
        STATUS_APPROVED,
        STATUS_DELEGATED,
        STATUS_ACHIEVED,
        STATUS_BLOCKED,
    },
}


class IntentLedgerError(Exception):
    """Fail-closed violation of the intent-ledger contract."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class IntentLedger:
    """Append-only, hash-chained, signed ledger of human intents (GOALS.json)."""

    def __init__(self, path: Path | None = None,
                 signer: ReceiptSigner | None = None) -> None:
        self.path = Path(path) if path is not None else (
            Path.home() / ".omnia" / "GOALS.json")
        self.signer = signer if signer is not None else ReceiptSigner()
        self._entries: list[dict[str, Any]] = []
        if self.path.exists():
            self._check_mode()
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if data.get("version") != INTENT_LEDGER_VERSION:
                raise IntentLedgerError(
                    "INTENT_LEDGER_BAD_VERSION:%s" % data.get("version"))
            self._entries = list(data.get("entries", []))
            self.verify()

    # -- persistence --------------------------------------------------

    def _check_mode(self) -> None:
        mode = stat.S_IMODE(self.path.stat().st_mode)
        if mode != 0o600:
            raise IntentLedgerError(
                "LEDGER_FILE_BAD_MODE:%s:%o (remediate: chmod 600 %s)"
                % (self.path, mode, self.path))

    def _flush(self) -> None:
        payload = {
            "version": INTENT_LEDGER_VERSION,
            "entries": self._entries,
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".new")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=1)
            fh.write("\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, self.path)
        self._check_mode()

    # -- entry construction -------------------------------------------

    def _append(self, entry: dict[str, Any]) -> dict[str, Any]:
        digest_input = {k: v for k, v in entry.items()
                        if k not in ("entry_hash", "alg", "signature")}
        entry_hash = canonical_digest(digest_input)
        alg, signature = self.signer.sign(entry_hash)
        signed = dict(entry)
        signed["entry_hash"] = entry_hash
        signed["alg"] = alg
        signed["signature"] = signature
        self._entries.append(signed)
        self._flush()
        return dict(signed)

    def _next_entry(self, intent_id: str, base: dict[str, Any]) -> dict:
        prev = self._entries[-1]["entry_hash"] if self._entries else _GENESIS
        entry = {
            "intent_id": intent_id,
            "ts": _now(),
            "prev_hash": prev,
        }
        entry.update(base)
        return self._append(entry)

    def _current(self, intent_id: str) -> dict[str, Any]:
        for e in self._entries:
            if e.get("intent_id") == intent_id:
                cur = e
        try:
            return cur  # noqa: F821
        except UnboundLocalError:
            raise IntentLedgerError(
                "INTENT_UNKNOWN:%s" % intent_id) from None

    @staticmethod
    def _gate_actor(entry: dict[str, Any], actor: str, action: str) -> None:
        if not isinstance(actor, str) or not actor.strip():
            raise IntentLedgerError(
                "INTENT_ACTOR_REQUIRED:%s" % action)
        if entry.get("author") == SYSTEM_AUTHOR and actor == SYSTEM_AUTHOR:
            raise IntentLedgerError(
                "INTENT_SELF_TRANSITION_FAIL:%s:%s" % (action,
                                                       entry["intent_id"]))

    # -- public API ----------------------------------------------------

    def propose(self, statement: str, source: str = SYSTEM_AUTHOR,
                metadata: dict[str, Any] | None = None) -> dict[str, Any]:
        if not isinstance(statement, str) or not statement.strip():
            raise IntentLedgerError("INTENT_STATEMENT_REQUIRED")
        intent_id = "intent-" + uuid.uuid4().hex[:12]
        self._next_entry(intent_id, {
            "action": "PROPOSE",
            "statement": statement,
            "statement_digest": canonical_digest({"statement": statement}),
            "author": source if isinstance(source, str) and source.strip()
                      else SYSTEM_AUTHOR,
            "status": STATUS_PROPOSED,
            "metadata": metadata or {},
            "human_gate": {"required": True, "approved_by": None,
                           "approved_at": None},
        })
        return self._current(intent_id)

    def _transition(self, intent_id: str, action: str, new_status: str,
                    actor: str, extra: dict[str, Any] | None = None,
                    note: str | None = None) -> dict[str, Any]:
        entry = self._current(intent_id)
        if entry["status"] in TERMINAL_STATUSES:
            raise IntentLedgerError(
                "INTENT_TERMINAL:%s:%s" % (intent_id, entry["status"]))
        if new_status not in _TRANSITIONS or entry["status"] not in \
                _TRANSITIONS[new_status]:
            raise IntentLedgerError(
                "INTENT_BAD_TRANSITION:%s:%s->%s"
                % (intent_id, entry["status"], new_status))
        self._gate_actor(entry, actor, action)
        base = {
            "action": action,
            "status": new_status,
            "actor": actor,
            "note": note,
            "human_gate": entry.get("human_gate"),
        }
        if extra:
            base.update(extra)
        if new_status == STATUS_APPROVED:
            base["human_gate"] = {"required": True, "approved_by": actor,
                                  "approved_at": _now()}
        self._next_entry(intent_id, base)
        return self._current(intent_id)

    def approve(self, intent_id: str, approved_by: str,
                note: str | None = None) -> dict[str, Any]:
        return self._transition(intent_id, "APPROVE", STATUS_APPROVED,
                                approved_by, note=note)

    def delegate(self, intent_id: str, task_ref: str, delegated_by: str,
                 note: str | None = None) -> dict[str, Any]:
        if not isinstance(task_ref, str) or not task_ref.strip():
            raise IntentLedgerError("INTENT_TASK_REF_REQUIRED")
        return self._transition(intent_id, "DELEGATE", STATUS_DELEGATED,
                                delegated_by,
                                extra={"task_ref": task_ref}, note=note)

    def mark(self, intent_id: str, status: str, actor: str,
             note: str | None = None) -> dict[str, Any]:
        if status not in (STATUS_ACHIEVED, STATUS_BLOCKED, STATUS_REJECTED):
            raise IntentLedgerError(
                "INTENT_BAD_MARK_STATUS:%s" % status)
        action = status.capitalize()
        return self._transition(intent_id, action, status, actor, note=note)

    def revoke(self, intent_id: str, actor: str,
               note: str | None = None) -> dict[str, Any]:
        return self._transition(intent_id, "REVOKE", STATUS_REVOKED,
                                actor, note=note)

    # -- inspection / verification ------------------------------------

    def entries(self, intent_id: str | None = None) -> list[dict[str, Any]]:
        if intent_id is None:
            return list(self._entries)
        return [e for e in self._entries if e.get("intent_id") == intent_id]

    def current(self, intent_id: str) -> dict[str, Any]:
        return dict(self._current(intent_id))

    def intents(self) -> list[dict[str, Any]]:
        seen: dict[str, dict[str, Any]] = {}
        for e in self._entries:
            seen[e["intent_id"]] = {
                "intent_id": e["intent_id"],
                "status": e["status"],
                "author": e.get("author"),
                "statement_digest": e.get("statement_digest"),
            }
        return list(seen.values())

    def verify(self) -> dict[str, Any]:
        prev = _GENESIS
        for i, e in enumerate(self._entries):
            if e.get("prev_hash") != prev:
                raise IntentLedgerError(
                    "INTENT_CHAIN_BROKEN:%d" % i)
            digest_input = {k: v for k, v in e.items()
                            if k not in ("entry_hash", "alg", "signature")}
            if canonical_digest(digest_input) != e.get("entry_hash"):
                raise IntentLedgerError("INTENT_DIGEST_MISMATCH:%d" % i)
            if not self.signer.verify(e["entry_hash"], e.get("alg", ""),
                                      e.get("signature", "")):
                raise IntentLedgerError("INTENT_SIGNATURE_INVALID:%d" % i)
            prev = e["entry_hash"]
        return {
            "verdict": "INTENT_LEDGER_OK",
            "entries": len(self._entries),
            "intents": len({e["intent_id"] for e in self._entries}),
        }
IL34MOD
echo "$M_SHA  $M.new" | sha256sum -c - >/dev/null 2>&1 || { echo "034_MOD_CHECKSUM_FAIL_NO_MV"; rm -f "$M.new"; exit 1; }
mv "$M.new" "$M"
cat > "$T.new" <<'IL34TST'
"""Behavioral tests for the Phase 100 Intent Ledger (gated GOALS.json)."""
import json, os, stat, unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from omnia_dev_engine.trust_core_v1.intent_ledger import (
    IntentLedger, IntentLedgerError, INTENT_LEDGER_VERSION,
    STATUS_PROPOSED, STATUS_APPROVED, STATUS_DELEGATED, STATUS_ACHIEVED,
    STATUS_REJECTED, STATUS_REVOKED,
)
from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner


def _make(tmp: Path) -> IntentLedger:
    return IntentLedger(path=tmp / "GOALS.json",
                        signer=ReceiptSigner(key=os.urandom(32)))


class TestIntentLedger(unittest.TestCase):
    def test_propose_and_happy_path_to_achieved(self):
        with TemporaryDirectory() as td:
            led = _make(Path(td))
            e = led.propose("build the demo", source="system")
            self.assertEqual(e["status"], STATUS_PROPOSED)
            self.assertEqual(e["human_gate"]["approved_by"], None)
            iid = e["intent_id"]
            led.approve(iid, approved_by="human-amir")
            led.delegate(iid, task_ref="task-42", delegated_by="human-amir")
            fin = led.mark(iid, STATUS_ACHIEVED, actor="human-amir")
            self.assertEqual(fin["status"], STATUS_ACHIEVED)
            self.assertEqual(fin["human_gate"]["approved_by"], "human-amir")
            self.assertEqual(led.verify()["verdict"], "INTENT_LEDGER_OK")

    def test_system_cannot_self_approve(self):
        with TemporaryDirectory() as td:
            led = _make(Path(td))
            iid = led.propose("autonomous goal", source="system")["intent_id"]
            with self.assertRaises(IntentLedgerError) as ctx:
                led.approve(iid, approved_by="system")
            self.assertIn("INTENT_SELF_TRANSITION_FAIL", str(ctx.exception))

    def test_bad_transitions_fail_closed(self):
        with TemporaryDirectory() as td:
            led = _make(Path(td))
            iid = led.propose("x", source="human-amir")["intent_id"]
            with self.assertRaises(IntentLedgerError) as ctx:
                led.delegate(iid, task_ref="t", delegated_by="human-amir")
            self.assertIn("INTENT_BAD_TRANSITION", str(ctx.exception))
            led.approve(iid, approved_by="human-amir")
            with self.assertRaises(IntentLedgerError):
                led.mark(iid, STATUS_ACHIEVED, actor="human-amir")
            with self.assertRaises(IntentLedgerError):
                led.mark(iid, "APPROVED", actor="human-amir")

    def test_empty_actor_and_unknown_intent_fail(self):
        with TemporaryDirectory() as td:
            led = _make(Path(td))
            iid = led.propose("y", source="human-amir")["intent_id"]
            with self.assertRaises(IntentLedgerError):
                led.approve(iid, approved_by="  ")
            with self.assertRaises(IntentLedgerError) as ctx:
                led.approve("intent-doesnotexist", approved_by="human")
            self.assertIn("INTENT_UNKNOWN", str(ctx.exception))

    def test_persistence_0600_reload_and_verify(self):
        with TemporaryDirectory() as td:
            tdp = Path(td)
            led = _make(tdp)
            iid = led.propose("durable goal", source="human-amir")["intent_id"]
            self.assertEqual(
                stat.S_IMODE((tdp / "GOALS.json").stat().st_mode), 0o600)
            led2 = IntentLedger(path=tdp / "GOALS.json", signer=led.signer)
            self.assertEqual(led2.current(iid)["status"], STATUS_PROPOSED)
            self.assertEqual(led2.verify()["entries"], 1)
            raw = json.loads((tdp / "GOALS.json").read_text())
            self.assertEqual(raw["version"], INTENT_LEDGER_VERSION)

    def test_tamper_detection_fail_closed(self):
        with TemporaryDirectory() as td:
            tdp = Path(td)
            led = _make(tdp)
            led.propose("tamper me", source="human-amir")
            p = tdp / "GOALS.json"
            data = json.loads(p.read_text())
            data["entries"][0]["statement"] = "forged"
            p.write_text(json.dumps(data))
            with self.assertRaises(IntentLedgerError) as ctx:
                IntentLedger(path=p, signer=led.signer)
            self.assertIn("INTENT_DIGEST_MISMATCH", str(ctx.exception))

    def test_bad_mode_fails_closed(self):
        with TemporaryDirectory() as td:
            tdp = Path(td)
            led = _make(tdp)
            led.propose("mode check", source="human-amir")
            p = tdp / "GOALS.json"
            p.chmod(0o644)
            with self.assertRaises(IntentLedgerError) as ctx:
                IntentLedger(path=p, signer=led.signer)
            self.assertIn("LEDGER_FILE_BAD_MODE", str(ctx.exception))

    def test_reject_and_revoke_terminal(self):
        with TemporaryDirectory() as td:
            led = _make(Path(td))
            iid = led.propose("rejected idea",
                              source="human-amir")["intent_id"]
            led.mark(iid, STATUS_REJECTED, actor="human-amir",
                     note="out of scope")
            self.assertEqual(led.current(iid)["status"], STATUS_REJECTED)
            with self.assertRaises(IntentLedgerError) as ctx:
                led.approve(iid, approved_by="human-amir")
            self.assertIn("INTENT_TERMINAL", str(ctx.exception))
            iid2 = led.propose("revoked idea",
                               source="human-amir")["intent_id"]
            led.approve(iid2, approved_by="human-amir")
            led.revoke(iid2, actor="human-amir", note="changed mind")
            self.assertEqual(led.current(iid2)["status"], STATUS_REVOKED)
            self.assertEqual(len(led.intents()), 2)


if __name__ == "__main__":
    unittest.main()
IL34TST
echo "$T_SHA  $T.new" | sha256sum -c - >/dev/null 2>&1 || { echo "034_TST_CHECKSUM_FAIL_NO_MV"; rm -f "$T.new"; exit 1; }
mv "$T.new" "$T"
echo "034_APPLIED"
