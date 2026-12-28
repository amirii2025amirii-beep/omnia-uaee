#!/usr/bin/env bash
# 054 (self-contained): Phase 95c - independent per-node federation keys.
# TWO gated artifacts:
#   omnia_dev_engine/trust_core_v1/federation_envelope.py (OLD->NEW,
#     ADDITIVE, back-compat):
#     - FederationImporter(..., peer_keys={sender_id: ReceiptSigner}):
#       envelope signature verified with the SENDER's registered signer;
#       row signatures verified with the ORIGINAL row signer resolved via
#       the envelope's receipt_signer_id (defaults to sender_id);
#       fail-closed PEER_KEY_UNKNOWN; peer-ledger re-attestation verifies
#       foreign rows with the row signer's key (hash/chain re-derivation
#       stays key-independent). Default mode (no peer_keys) unchanged.
#     - FederationExporter(..., attest_signer=..., receipt_signer_id=...):
#       lets a relay attest a FOREIGN slice against the original sender's
#       key and state who signed the rows; defaults keep legacy output
#       (plus the new receipt_signer_id field, set to sender_id).
#   tests/test_federation_peer_keys.py (5 tests): A->B->C with THREE
#     independent keys end-to-end (+JSON roundtrip); default mode now
#     REJECTS a foreign sender's envelope (shared-anchor era over);
#     PEER_KEY_UNKNOWN fail-closed; malicious relay re-signing with its
#     own legit key still caught by row-hash recompute; impersonation +
#     registry validation fail-closed.
# Both .new files written AND gated before any mv; partial-state guard
# like 042-051. Constants embedded (94N-fix).
M="omnia_dev_engine/trust_core_v1/federation_envelope.py"
T="tests/test_federation_peer_keys.py"
M_OLD="9f079f2d1d86d3eaec41afdc7352315a81a429e931d1fe214ebdc1ba9f21fd67"
M_NEW="9de47ee0e6c4962eedf5b6f3405ce6198c0c0b4587645b7db4b8d37ec2318d94"
T_SHA="d20c7ea432d6f20471d4551621ef0a09c1734d60af0a6a7a8c3766036e89c17f"
if [ -f "$M" ] && [ -f "$T" ] && echo "$M_NEW  $M" | sha256sum -c - >/dev/null 2>&1 && echo "$T_SHA  $T" | sha256sum -c - >/dev/null 2>&1; then echo "054_ALREADY_PRESENT"; exit 0; fi
M_IS_NEW=0
if [ -f "$M" ] && echo "$M_NEW  $M" | sha256sum -c - >/dev/null 2>&1; then M_IS_NEW=1; fi
if [ "$M_IS_NEW" = "1" ] || [ -f "$T" ]; then echo "054_PARTIAL_STATE_FAIL_STOP"; exit 1; fi
if [ ! -f "$M" ]; then echo "054_MODULE_MISSING_FAIL_STOP"; exit 1; fi
echo "$M_OLD  $M" | sha256sum -c - >/dev/null 2>&1 || { echo "054_MOD_PRE_GATE_FAIL_STOP"; exit 1; }
cat > "$M.new" <<'P54MOD'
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
P54MOD
echo "$M_NEW  $M.new" | sha256sum -c - >/dev/null 2>&1 || { echo "054_MOD_CHECKSUM_FAIL_NO_MV"; rm -f "$M.new" "$T.new"; exit 1; }
cat > "$T.new" <<'P54TST'
"""Queue step 054: Phase 95c - independent per-node keys in federation.

Additive test for the ``peer_keys`` registry on FederationImporter: each
node holds its OWN ReceiptSigner, receivers verify envelope and row
signatures with the SENDER's registered key (fail-closed
PEER_KEY_UNKNOWN), and the malicious-relay case is still caught by the
receiver's independent row-hash recompute even when the relay re-signs
with its own legitimately-registered key. Default mode (no peer_keys)
keeps the legacy single-signer behavior - proven by rejecting a foreign
sender's envelope that the old shared-anchor design would have accepted.
NO other module behavior changes.
"""
from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import unittest

from omnia_dev_engine.trust_core_v1.execution_broker import ExecutionReceipt
from omnia_dev_engine.trust_core_v1.federation_envelope import (
    FederationExporter,
    FederationImporter,
)
from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner
from omnia_dev_engine.trust_core_v1.universal_data_model import canonical_digest

TS = "2026-12-29T00:00:00+00:00"
RULE = {"rule_id": "ALLOW-PLAN-STEP", "action_type": "PLAN_STEP",
        "verdict": "ALLOW", "risk_level": "LOW"}


def _receipt(signer, *, execution_id, prev=""):
    rec = ExecutionReceipt(
        execution_id=execution_id,
        authorization_id="auth-95c",
        executor_kind="SIMULATED",
        status="EXECUTED",
        requested_at=TS,
        executed_at=TS,
        input_digest=canonical_digest({"goal": execution_id}),
        output_digest=canonical_digest({"result": execution_id}),
        error_note=None,
        prev_receipt_hash=prev,
    )
    alg, sig = signer.sign(rec.receipt_hash)
    object.__setattr__(rec, "signature_alg", alg)
    object.__setattr__(rec, "signature", sig)
    return rec


class IndependentPeerKeysTests(unittest.TestCase):
    """A -> B -> C with THREE independent ReceiptSigners (Phase 95c)."""

    def setUp(self):
        self.signer_a = ReceiptSigner(b"a" * 32)
        self.signer_b = ReceiptSigner(b"b" * 32)
        self.signer_c = ReceiptSigner(b"c" * 32)
        self.paths = []
        for tag in ("a", "b", "c"):
            fd, path = tempfile.mkstemp(suffix=f".95c{tag}.sqlite3")
            os.close(fd)
            os.unlink(path)
            self.paths.append(path)
        self.db_a, self.db_b, self.db_c = self.paths

    def tearDown(self):
        for p in self.paths:
            if os.path.exists(p):
                os.unlink(p)

    def _node_a_export(self):
        ledger_prev = ""
        from omnia_dev_engine.trust_core_v1.ledger_store import SQLiteLedger
        ledger = SQLiteLedger(self.db_a)
        prev = ""
        for i in (1, 2):
            rec = _receipt(self.signer_a, execution_id=f"ex-a{i}", prev=prev)
            ledger.append_receipt(rec)
            prev = rec.receipt_hash
        ledger.close()
        return FederationExporter(self.db_a, self.signer_a, "omnia-node-a",
                                  policy_rules=[RULE]).export()

    def test_three_node_chain_with_independent_node_keys(self) -> None:
        self.assertNotEqual(self.signer_a.key_id, self.signer_b.key_id)
        self.assertNotEqual(self.signer_b.key_id, self.signer_c.key_id)
        env_a = self._node_a_export()
        res_b = FederationImporter(
            self.signer_b, peer_db_path=self.db_b,
            peer_keys={"omnia-node-a": self.signer_a},
        ).import_envelope(env_a)
        self.assertEqual(res_b["status"], "ACCEPTED")
        self.assertTrue(res_b["peer_attestation"]["attested"])
        # B relays a FOREIGN slice: envelope signed by B, rows still
        # signed by A (receipt_signer_id says so)
        env_b = FederationExporter(
            self.db_b, self.signer_b, "omnia-node-b", policy_rules=[RULE],
            attest_signer=self.signer_a, receipt_signer_id="omnia-node-a",
        ).export()
        self.assertEqual(env_b["receipt_signer_id"], "omnia-node-a")
        relayed = json.loads(json.dumps(env_b))
        res_c = FederationImporter(
            self.signer_c, peer_db_path=self.db_c,
            peer_keys={"omnia-node-b": self.signer_b,
                       "omnia-node-a": self.signer_a},
        ).import_envelope(relayed)
        self.assertEqual(res_c["status"], "ACCEPTED")
        self.assertEqual(res_c["receipt_count"], 2)

    def test_default_mode_rejects_foreign_sender_envelope(self) -> None:
        env_a = self._node_a_export()
        res = FederationImporter(self.signer_b).import_envelope(env_a)
        self.assertEqual(res["status"], "REJECTED")
        self.assertIn("ENVELOPE_SIGNATURE_INVALID", res["reasons"])

    def test_unknown_sender_rejected_and_never_persisted(self) -> None:
        env_a = self._node_a_export()
        res = FederationImporter(
            self.signer_b, peer_db_path=self.db_b,
            peer_keys={"omnia-node-b": self.signer_b},
        ).import_envelope(env_a)
        self.assertEqual(res["status"], "REJECTED")
        self.assertIn("PEER_KEY_UNKNOWN", res["reasons"])
        self.assertFalse(os.path.exists(self.db_b))

    def test_malicious_relay_valid_key_caught_by_hash_recompute(self) -> None:
        env_a = self._node_a_export()
        FederationImporter(
            self.signer_b, peer_db_path=self.db_b,
            peer_keys={"omnia-node-a": self.signer_a},
        ).import_envelope(env_a)
        env_b = FederationExporter(
            self.db_b, self.signer_b, "omnia-node-b", policy_rules=[RULE],
            attest_signer=self.signer_a, receipt_signer_id="omnia-node-a",
        ).export()
        # the relay itself is malicious: tampers a row AND re-signs the
        # envelope with its OWN legitimately-registered key
        env_b["receipt_rows"][0]["status"] = "EXECUTION_FAILED"
        env_b["signature_alg"], env_b["signature"] = self.signer_b.sign(
            canonical_digest({k: v for k, v in env_b.items()
                              if k not in ("signature_alg", "signature")}))
        res_c = FederationImporter(
            self.signer_c, peer_db_path=self.db_c,
            peer_keys={"omnia-node-b": self.signer_b,
                       "omnia-node-a": self.signer_a},
        ).import_envelope(env_b)
        # envelope signature is VALID (attacker holds B's key) but the
        # receiver's independent row-hash recompute still catches it
        self.assertEqual(res_c["status"], "REJECTED")
        self.assertIn("RECEIPT_HASH_MISMATCH", res_c["reasons"])

    def test_impersonation_and_registry_validation_fail_closed(self) -> None:
        env_a = self._node_a_export()
        # attacker re-signs with its own key but claims to be omnia-node-a
        forged = dict(env_a)
        forged["signature_alg"], forged["signature"] = self.signer_b.sign(
            canonical_digest({k: v for k, v in forged.items()
                              if k not in ("signature_alg", "signature")}))
        res = FederationImporter(
            self.signer_c,
            peer_keys={"omnia-node-a": self.signer_a},
        ).import_envelope(forged)
        self.assertEqual(res["status"], "REJECTED")
        self.assertIn("ENVELOPE_SIGNATURE_INVALID", res["reasons"])
        # registry validation is fail-closed
        with self.assertRaises(ValueError):
            FederationImporter(self.signer_c, peer_keys={})
        with self.assertRaises(ValueError):
            FederationImporter(self.signer_c, peer_keys={"x": "not-a-signer"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
P54TST
echo "$T_SHA  $T.new" | sha256sum -c - >/dev/null 2>&1 || { echo "054_TEST_CHECKSUM_FAIL_NO_MV"; rm -f "$M.new" "$T.new"; exit 1; }
mv "$M.new" "$M"
mv "$T.new" "$T"
echo "054_MODULE_OK"
echo "054_TESTS_OK"
echo "054_APPLIED"
