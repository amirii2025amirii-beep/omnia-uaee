import json
import os
import sqlite3
import tempfile
import unittest

from omnia_dev_engine.trust_core_v1.execution_broker import ExecutionReceipt
from omnia_dev_engine.trust_core_v1.federation_envelope import (
    KIND_RECEIPT_AND_POLICY_SNAPSHOT,
    FEDERATION_ENVELOPE_VERSION,
    FederationExporter,
    FederationImporter,
)
from omnia_dev_engine.trust_core_v1.ledger_store import SQLiteLedger
from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner
from omnia_dev_engine.trust_core_v1.universal_data_model import canonical_digest

TS = "2026-12-20T10:00:00+00:00"
RULE = {"rule_id": "ALLOW-PLAN-STEP", "action_type": "PLAN_STEP",
        "verdict": "ALLOW", "risk_level": "LOW"}


def _receipt(signer, *, execution_id, status="EXECUTED", prev=""):
    rec = ExecutionReceipt(
        execution_id=execution_id,
        authorization_id="auth-1",
        executor_kind="SIMULATED",
        status=status,
        requested_at=TS,
        executed_at=TS if status == "EXECUTED" else None,
        input_digest=canonical_digest({"goal": execution_id}),
        output_digest=canonical_digest({"result": execution_id})
        if status == "EXECUTED" else None,
        error_note=None if status == "EXECUTED" else "BLOCKED_BY_GATE:DENY",
        prev_receipt_hash=prev,
    )
    alg, sig = signer.sign(rec.receipt_hash)
    object.__setattr__(rec, "signature_alg", alg)
    object.__setattr__(rec, "signature", sig)
    return rec


class TestFederationEnvelope(unittest.TestCase):
    def setUp(self):
        self.signer = ReceiptSigner(b"f" * 32)
        fd, self.db = tempfile.mkstemp(suffix=".sqlite3")
        os.close(fd)
        os.unlink(self.db)
        ledger = SQLiteLedger(self.db)
        prev = ""
        for i, status in enumerate(("EXECUTED", "BLOCKED_BY_GATE", "EXECUTED")):
            rec = _receipt(self.signer, execution_id=f"ex-{i}", status=status,
                           prev=prev)
            ledger.append_receipt(rec)
            prev = rec.receipt_hash
        ledger.close()
        self.paths = [self.db]

    def tearDown(self):
        for p in self.paths:
            if os.path.exists(p):
                os.unlink(p)

    def _peer_path(self, tag="peer"):
        fd, path = tempfile.mkstemp(suffix=f".{tag}.sqlite3")
        os.close(fd)
        os.unlink(path)
        self.paths.append(path)
        return path

    def _export(self):
        return FederationExporter(self.db, self.signer, "omnia-alpha",
                                  policy_rules=[RULE]).export()

    def test_happy_roundtrip_accepted(self):
        env = self._export()
        res = FederationImporter(self.signer).import_envelope(env)
        self.assertEqual(res["status"], "ACCEPTED")
        self.assertEqual(res["reasons"], [])
        self.assertEqual(res["receipt_count"], 3)

    def test_json_roundtrip_accepted(self):
        env = json.loads(json.dumps(self._export()))
        res = FederationImporter(self.signer).import_envelope(env)
        self.assertEqual(res["status"], "ACCEPTED")

    def test_persisted_peer_ledger_re_attested(self):
        env = self._export()
        peer = self._peer_path()
        res = FederationImporter(self.signer, peer_db_path=peer).import_envelope(env)
        self.assertEqual(res["status"], "ACCEPTED")
        self.assertTrue(res["peer_attestation"]["attested"])
        self.assertEqual(res["peer_attestation"]["receipt_count"], 3)
        conn = sqlite3.connect(peer)
        n = conn.execute("SELECT COUNT(*) FROM receipts").fetchone()[0]
        conn.close()
        self.assertEqual(n, 3)

    def test_export_blocked_when_source_tampered(self):
        conn = sqlite3.connect(self.db)
        conn.execute("UPDATE receipts SET status='EXECUTION_FAILED' WHERE id=2")
        conn.commit()
        conn.close()
        with self.assertRaises(ValueError) as ctx:
            self._export()
        self.assertIn("EXPORT_BLOCKED_SOURCE_NOT_ATTESTED", str(ctx.exception))

    def test_export_blocked_when_row_deleted(self):
        conn = sqlite3.connect(self.db)
        conn.execute("DELETE FROM receipts WHERE id=2")
        conn.commit()
        conn.close()
        with self.assertRaises(ValueError):
            self._export()

    def test_tampered_envelope_payload_rejected(self):
        env = self._export()
        env["receipt_rows"][1]["status"] = "EXECUTION_FAILED"
        res = FederationImporter(self.signer).import_envelope(env)
        self.assertEqual(res["status"], "REJECTED")
        self.assertIn("ENVELOPE_SIGNATURE_INVALID", res["reasons"])

    def test_tampered_envelope_signature_rejected(self):
        env = self._export()
        env["signature"] = "ff" + env["signature"][2:]
        res = FederationImporter(self.signer).import_envelope(env)
        self.assertEqual(res["status"], "REJECTED")
        self.assertIn("ENVELOPE_SIGNATURE_INVALID", res["reasons"])

    def test_wrong_receiver_key_rejected(self):
        env = self._export()
        other = ReceiptSigner(b"z" * 32)
        res = FederationImporter(other).import_envelope(env)
        self.assertEqual(res["status"], "REJECTED")
        self.assertIn("ENVELOPE_SIGNATURE_INVALID", res["reasons"])

    def test_tampered_policy_rules_rejected(self):
        env = self._export()
        env["policy_rules"][0]["verdict"] = "DENY"
        res = FederationImporter(self.signer).import_envelope(env)
        self.assertEqual(res["status"], "REJECTED")

    def test_receipt_signature_tamper_inside_envelope_rejected(self):
        env = self._export()
        env["receipt_rows"][0]["signature"] = "ab" * 40
        # a buggy/malicious SENDER re-signs the envelope after tampering a row:
        env["signature_alg"], env["signature"] = self.signer.sign(
            canonical_digest({k: v for k, v in env.items()
                              if k not in ("signature_alg", "signature")}))
        res = FederationImporter(self.signer).import_envelope(env)
        self.assertEqual(res["status"], "REJECTED")
        self.assertIn("RECEIPT_SIGNATURE_INVALID", res["reasons"])

    def test_unsupported_version_rejected(self):
        env = self._export()
        env["version"] = "omnia-federation-v0"
        res = FederationImporter(self.signer).import_envelope(env)
        self.assertEqual(res["status"], "REJECTED")
        self.assertIn("UNSUPPORTED_VERSION", res["reasons"])

    def test_unknown_kind_rejected(self):
        env = self._export()
        env["kind"] = "MYSTERY"
        res = FederationImporter(self.signer).import_envelope(env)
        self.assertIn("UNKNOWN_KIND", res["reasons"])

    def test_non_dict_envelope_rejected(self):
        res = FederationImporter(self.signer).import_envelope("not-a-dict")
        self.assertEqual(res["status"], "REJECTED")
        self.assertIn("ENVELOPE_MUST_BE_DICT", res["reasons"])

    def test_bad_rows_and_rules_rejected(self):
        env = self._export()
        env["receipt_rows"] = "nope"
        res = FederationImporter(self.signer).import_envelope(env)
        self.assertIn("BAD_RECEIPT_ROWS", res["reasons"])
        env2 = self._export()
        env2["policy_rules"] = [RULE, "junk"]
        res2 = FederationImporter(self.signer).import_envelope(env2)
        self.assertIn("BAD_POLICY_RULES", res2["reasons"])

    def test_missing_sender_id_rejected(self):
        env = self._export()
        env["sender_id"] = "  "
        res = FederationImporter(self.signer).import_envelope(env)
        self.assertIn("MISSING_SENDER_ID", res["reasons"])

    def test_constructor_errors(self):
        with self.assertRaises(ValueError):
            FederationExporter("", self.signer, "alpha")
        with self.assertRaises(ValueError):
            FederationExporter(self.db, "not-a-signer", "alpha")
        with self.assertRaises(ValueError):
            FederationExporter(self.db, self.signer, "")
        with self.assertRaises(ValueError):
            FederationExporter(self.db, self.signer, "alpha", policy_rules="bad")
        with self.assertRaises(ValueError):
            FederationImporter("not-a-signer")
        with self.assertRaises(ValueError):
            FederationImporter(self.signer, peer_db_path="")


if __name__ == "__main__":
    unittest.main()
