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
