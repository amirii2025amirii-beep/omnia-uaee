#!/usr/bin/env bash
# 051 (self-contained): Phase 95b - three-node federation relay chain.
# ADDITIVE test-only step: NEW test file tests/test_federation_three_node.py
# (5 tests) proving an A -> B -> C relay chain with the existing
# FederationEnvelope contract, NO module change: hop 1 (A exports, B
# verifies/persists/attests into a SEPARATE peer ledger), relay hop (B
# re-exports the foreign slice under its own sender_id, original row
# signatures and chain links preserved), hop 2 (C re-derives every hash,
# re-walks the chain, re-verifies signatures, persists, re-attests).
# Fail-closed at every hop: tampered hop-1 envelope REJECTED and NEVER
# persisted; malicious relay that tampers a row AND re-signs the envelope
# is caught by C's independent row-hash recompute (RECEIPT_HASH_MISMATCH);
# JSON transport roundtrip survives. NO key material, NO network.
# Checksum-gated, fail-closed, idempotent. Constants embedded (94N-fix).
T="tests/test_federation_three_node.py"
T_SHA="2524a8f432882150b5d0dadfa1ff007490b26dfa79769008fc65c0e1d6be49ce"
if [ -f "$T" ] && echo "$T_SHA  $T" | sha256sum -c - >/dev/null 2>&1; then echo "051_ALREADY_PRESENT"; exit 0; fi
if [ -f "$T" ]; then echo "051_PARTIAL_STATE_FAIL_STOP"; exit 1; fi
cat > "$T.new" <<'P51TST'
"""Queue step 051: Phase 95b - three-node federation relay chain (A -> B -> C).

Additive test-only step, NO module change. Honesty: the relay simulates a
shared trust anchor (one ReceiptSigner key, same as the existing two-node
tests); distinct sender_ids make each hop explicit. Per the module contract,
a foreign chain is never spliced into the receiver's own receipt chain -
each hop persists into a SEPARATE peer ledger and re-attests it.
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
from omnia_dev_engine.trust_core_v1.ledger_store import SQLiteLedger
from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner
from omnia_dev_engine.trust_core_v1.universal_data_model import canonical_digest

TS = "2026-12-29T00:00:00+00:00"
RULE = {"rule_id": "ALLOW-PLAN-STEP", "action_type": "PLAN_STEP",
        "verdict": "ALLOW", "risk_level": "LOW"}


def _receipt(signer, *, execution_id, prev=""):
    rec = ExecutionReceipt(
        execution_id=execution_id,
        authorization_id="auth-95b",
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


class ThreeNodeRelayTests(unittest.TestCase):
    """A exports -> B verifies/persists/attests -> B relays -> C verifies."""

    def setUp(self):
        self.signer = ReceiptSigner(b"3" * 32)
        self.paths = []
        for tag in ("a", "b", "c"):
            fd, path = tempfile.mkstemp(suffix=f".95b{tag}.sqlite3")
            os.close(fd)
            os.unlink(path)
            self.paths.append(path)
        self.db_a, self.db_b, self.db_c = self.paths

    def tearDown(self):
        for p in self.paths:
            if os.path.exists(p):
                os.unlink(p)

    def _node_a(self):
        ledger = SQLiteLedger(self.db_a)
        prev = ""
        for i in (1, 2):
            rec = _receipt(self.signer, execution_id=f"ex-a{i}", prev=prev)
            ledger.append_receipt(rec)
            prev = rec.receipt_hash
        ledger.close()
        return FederationExporter(self.db_a, self.signer, "omnia-node-a",
                                  policy_rules=[RULE]).export()

    def test_three_node_relay_chain_end_to_end(self) -> None:
        env_a = self._node_a()
        res_b = FederationImporter(self.signer, peer_db_path=self.db_b
                                   ).import_envelope(env_a)
        self.assertEqual(res_b["status"], "ACCEPTED")
        self.assertEqual(res_b["reasons"], [])
        self.assertTrue(res_b["peer_attestation"]["attested"])
        self.assertEqual(res_b["peer_attestation"]["receipt_count"], 2)

        env_b = FederationExporter(self.db_b, self.signer, "omnia-node-b",
                                   policy_rules=[RULE]).export()
        res_c = FederationImporter(self.signer, peer_db_path=self.db_c
                                   ).import_envelope(env_b)
        self.assertEqual(res_c["status"], "ACCEPTED")
        self.assertEqual(res_c["reasons"], [])
        self.assertTrue(res_c["peer_attestation"]["attested"])
        self.assertEqual(res_c["peer_attestation"]["receipt_count"], 2)
        conn = sqlite3.connect(self.db_c)
        n = conn.execute("SELECT COUNT(*) FROM receipts").fetchone()[0]
        conn.close()
        self.assertEqual(n, 2)

    def test_relay_preserves_original_rows_and_provenance(self) -> None:
        env_a = self._node_a()
        FederationImporter(self.signer, peer_db_path=self.db_b
                           ).import_envelope(env_a)
        env_b = FederationExporter(self.db_b, self.signer, "omnia-node-b",
                                   policy_rules=[RULE]).export()
        # the relay hop is explicit: same rows, new sender_id
        self.assertEqual(env_b["sender_id"], "omnia-node-b")
        self.assertNotEqual(env_b["sender_id"], env_a["sender_id"])
        self.assertEqual(env_b["receipt_rows"], env_a["receipt_rows"])
        # C re-derives every hash, re-walks the chain, re-verifies signatures
        res_c = FederationImporter(self.signer, peer_db_path=self.db_c
                                   ).import_envelope(env_b)
        self.assertEqual(res_c["status"], "ACCEPTED")
        conn = sqlite3.connect(self.db_c)
        rows = conn.execute(
            "SELECT execution_id, receipt_hash, signature, prev_receipt_hash "
            "FROM receipts ORDER BY id").fetchall()
        conn.close()
        self.assertEqual([r[0] for r in rows], ["ex-a1", "ex-a2"])
        self.assertEqual(rows[0][3], "")
        self.assertEqual(rows[1][3], rows[0][1])
        self.assertEqual([r[1] for r in rows],
                         [row["receipt_hash"] for row in env_a["receipt_rows"]])

    def test_b_rejects_tampered_hop1_and_never_persists(self) -> None:
        env_a = self._node_a()
        env_a["receipt_rows"][1]["status"] = "EXECUTION_FAILED"
        res_b = FederationImporter(self.signer, peer_db_path=self.db_b
                                   ).import_envelope(env_a)
        self.assertEqual(res_b["status"], "REJECTED")
        self.assertIn("ENVELOPE_SIGNATURE_INVALID", res_b["reasons"])
        self.assertFalse(os.path.exists(self.db_b))

    def test_c_rejects_malicious_relay_resigned_by_sender(self) -> None:
        env_a = self._node_a()
        FederationImporter(self.signer, peer_db_path=self.db_b
                           ).import_envelope(env_a)
        env_b = FederationExporter(self.db_b, self.signer, "omnia-node-b",
                                   policy_rules=[RULE]).export()
        # a malicious relay tampers a row AND re-signs the envelope
        env_b["receipt_rows"][0]["status"] = "EXECUTION_FAILED"
        env_b["signature_alg"], env_b["signature"] = self.signer.sign(
            canonical_digest({k: v for k, v in env_b.items()
                              if k not in ("signature_alg", "signature")}))
        res_c = FederationImporter(self.signer, peer_db_path=self.db_c
                                   ).import_envelope(env_b)
        # the re-signed envelope signature is valid, but C re-derives every
        # row hash independently - the tampered row cannot hide
        self.assertEqual(res_c["status"], "REJECTED")
        self.assertIn("RECEIPT_HASH_MISMATCH", res_c["reasons"])

    def test_relay_survives_json_transport_roundtrip(self) -> None:
        env_a = self._node_a()
        FederationImporter(self.signer, peer_db_path=self.db_b
                           ).import_envelope(env_a)
        env_b = FederationExporter(self.db_b, self.signer, "omnia-node-b",
                                   policy_rules=[RULE]).export()
        relayed = json.loads(json.dumps(env_b))
        res_c = FederationImporter(self.signer, peer_db_path=self.db_c
                                   ).import_envelope(relayed)
        self.assertEqual(res_c["status"], "ACCEPTED")
        self.assertEqual(res_c["receipt_count"], 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
P51TST
echo "$T_SHA  $T.new" | sha256sum -c - >/dev/null 2>&1 || { echo "051_TEST_CHECKSUM_FAIL_NO_MV"; rm -f "$T.new"; exit 1; }
mv "$T.new" "$T"
echo "051_TESTS_OK"
echo "051_APPLIED"
