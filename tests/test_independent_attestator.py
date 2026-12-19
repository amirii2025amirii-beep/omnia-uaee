import sqlite3
import tempfile
import os
import unittest

from omnia_dev_engine.trust_core_v1.execution_broker import ExecutionReceipt
from omnia_dev_engine.trust_core_v1.independent_attestator import IndependentAttestator
from omnia_dev_engine.trust_core_v1.ledger_store import SQLiteLedger
from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner
from omnia_dev_engine.trust_core_v1.universal_data_model import canonical_digest

TS = "2026-12-20T10:00:00+00:00"


def _receipt(signer, *, execution_id, status="EXECUTED", prev="",
             error_note=None, output=None):
    if output is None:
        output = canonical_digest({"result": execution_id})
    rec = ExecutionReceipt(
        execution_id=execution_id,
        authorization_id="auth-1",
        executor_kind="SIMULATED",
        status=status,
        requested_at=TS,
        executed_at=TS if status == "EXECUTED" else None,
        input_digest=canonical_digest({"goal": execution_id}),
        output_digest=output if status == "EXECUTED" else None,
        error_note=error_note if status != "EXECUTED" else None,
        prev_receipt_hash=prev,
    )
    alg, sig = signer.sign(rec.receipt_hash)
    object.__setattr__(rec, "signature_alg", alg)
    object.__setattr__(rec, "signature", sig)
    return rec


def _build_ledger(signer, statuses):
    """Build a fresh ledger file with one receipt per status in `statuses`."""
    fd, path = tempfile.mkstemp(suffix=".sqlite3")
    os.close(fd)
    os.unlink(path)
    ledger = SQLiteLedger(path)
    prev = ""
    for i, status in enumerate(statuses):
        note = f"BLOCKED_BY_GATE:DENY" if status == "BLOCKED_BY_GATE" else "EXECUTION_ERROR:ValueError:boom"
        rec = _receipt(signer, execution_id=f"ex-{i}", status=status, prev=prev,
                       error_note=note)
        ledger.append_receipt(rec)
        prev = rec.receipt_hash
    ledger.close()
    return path


def _gap_codes(report):
    return [g["code"] for g in report["gaps"]]


class TestIndependentAttestator(unittest.TestCase):
    def setUp(self):
        self.key = b"k" * 32
        self.signer = ReceiptSigner(self.key)
        self.paths = []

    def tearDown(self):
        for p in self.paths:
            if os.path.exists(p):
                os.unlink(p)

    def _ledger(self, statuses=("EXECUTED", "EXECUTED", "BLOCKED_BY_GATE")):
        path = _build_ledger(self.signer, list(statuses))
        self.paths.append(path)
        return path

    def test_happy_path_green_ledger(self):
        att = IndependentAttestator(self._ledger(), self.signer).attest()
        self.assertTrue(att["attested"])
        self.assertTrue(att["chain_valid"])
        self.assertTrue(att["hashes_valid"])
        self.assertTrue(att["signatures_valid"])
        self.assertEqual(att["receipt_count"], 3)
        self.assertEqual(att["gaps"], [])
        self.assertEqual(att["attestator"], "independent-attestator-v1")

    def test_empty_ledger_vacuously_intact(self):
        att = IndependentAttestator(self._ledger(statuses=[]), self.signer).attest()
        self.assertTrue(att["attested"])
        self.assertEqual(att["receipt_count"], 0)
        self.assertTrue(att["chain_valid"])
        self.assertEqual(att["gaps"], [])

    def test_tampered_payload_field_detected(self):
        path = self._ledger()
        conn = sqlite3.connect(path)
        conn.execute("UPDATE receipts SET status='EXECUTION_FAILED' WHERE id=2")
        conn.commit()
        conn.close()
        att = IndependentAttestator(path, self.signer).attest()
        self.assertFalse(att["attested"])
        self.assertIn("RECEIPT_HASH_MISMATCH", _gap_codes(att))
        # signature was over the ORIGINAL receipt_hash: still cryptographically
        # valid, the tamper is caught by independent hash re-derivation alone
        self.assertIn("MISSING_FIELD", _gap_codes(att))
        self.assertFalse(att["hashes_valid"])

    def test_tampered_stored_hash_breaks_next_link(self):
        path = self._ledger()
        conn = sqlite3.connect(path)
        conn.execute("UPDATE receipts SET receipt_hash='deadbeef' WHERE id=1")
        conn.commit()
        conn.close()
        att = IndependentAttestator(path, self.signer).attest()
        self.assertFalse(att["attested"])
        codes = _gap_codes(att)
        self.assertIn("RECEIPT_HASH_MISMATCH", codes)
        self.assertIn("CHAIN_LINK_BROKEN", codes)
        self.assertFalse(att["chain_valid"])

    def test_broken_chain_link_detected(self):
        path = self._ledger()
        conn = sqlite3.connect(path)
        conn.execute("UPDATE receipts SET prev_receipt_hash='forged' WHERE id=2")
        conn.commit()
        conn.close()
        att = IndependentAttestator(path, self.signer).attest()
        self.assertFalse(att["attested"])
        self.assertIn("CHAIN_LINK_BROKEN", _gap_codes(att))
        self.assertFalse(att["chain_valid"])

    def test_deleted_middle_row_detected(self):
        path = self._ledger()
        conn = sqlite3.connect(path)
        conn.execute("DELETE FROM receipts WHERE id=2")
        conn.commit()
        conn.close()
        att = IndependentAttestator(path, self.signer).attest()
        self.assertFalse(att["attested"])
        self.assertIn("CHAIN_LINK_BROKEN", _gap_codes(att))
        self.assertEqual(att["receipt_count"], 2)

    def test_wrong_key_fails_all_signatures_chain_still_valid(self):
        path = self._ledger()
        other = ReceiptSigner(b"other-key".ljust(32, b"-"))
        att = IndependentAttestator(path, other).attest()
        self.assertFalse(att["attested"])
        self.assertFalse(att["signatures_valid"])
        self.assertTrue(att["chain_valid"])  # only signatures fail
        self.assertEqual(_gap_codes(att).count("SIGNATURE_INVALID"), 3)

    def test_tampered_signature_detected(self):
        path = self._ledger()
        conn = sqlite3.connect(path)
        conn.execute(
            "UPDATE receipts SET signature=replace(signature, substr(signature,1,2), 'ff') "
            "WHERE id=3"
        )
        conn.commit()
        conn.close()
        att = IndependentAttestator(path, self.signer).attest()
        self.assertFalse(att["attested"])
        self.assertIn("SIGNATURE_INVALID", _gap_codes(att))
        self.assertTrue(att["chain_valid"])
        self.assertTrue(att["hashes_valid"])

    def test_unknown_signature_alg_rejected(self):
        path = self._ledger()
        conn = sqlite3.connect(path)
        conn.execute("UPDATE receipts SET signature_alg='BOGUS' WHERE id=1")
        conn.commit()
        conn.close()
        att = IndependentAttestator(path, self.signer).attest()
        self.assertFalse(att["attested"])
        self.assertIn("SIGNATURE_INVALID", _gap_codes(att))

    def test_unknown_status_gap(self):
        path = self._ledger()
        conn = sqlite3.connect(path)
        conn.execute("UPDATE receipts SET status='WEIRD' WHERE id=1")
        conn.commit()
        conn.close()
        att = IndependentAttestator(path, self.signer).attest()
        self.assertFalse(att["attested"])
        self.assertIn("UNKNOWN_STATUS", _gap_codes(att))

    def test_unreadable_missing_file_fail_closed(self):
        att = IndependentAttestator("/nonexistent/omnia/never.sqlite3", self.signer).attest()
        self.assertFalse(att["attested"])
        self.assertIn("LEDGER_UNREADABLE", _gap_codes(att))
        self.assertEqual(att["receipt_count"], 0)

    def test_not_a_sqlite_file_fail_closed(self):
        fd, path = tempfile.mkstemp(suffix=".sqlite3")
        os.close(fd)
        self.paths.append(path)
        with open(path, "w") as fh:
            fh.write("this is not a database")
        att = IndependentAttestator(path, self.signer).attest()
        self.assertFalse(att["attested"])
        self.assertIn("LEDGER_UNREADABLE", _gap_codes(att))

    def test_constructor_errors(self):
        with self.assertRaises(ValueError):
            IndependentAttestator("", self.signer)
        with self.assertRaises(ValueError):
            IndependentAttestator(123, self.signer)
        with self.assertRaises(ValueError):
            IndependentAttestator(self._ledger(), None)
        with self.assertRaises(ValueError):
            IndependentAttestator(self._ledger(), "not-a-signer")

    def test_attest_never_raises_on_fully_trashed_ledger(self):
        path = self._ledger()
        conn = sqlite3.connect(path)
        conn.execute("UPDATE receipts SET receipt_hash='x' || id, prev_receipt_hash='y', "
                     "status='Z', signature_alg='', signature='zz'")
        conn.commit()
        conn.close()
        att = IndependentAttestator(path, self.signer).attest()
        self.assertIsInstance(att, dict)
        self.assertFalse(att["attested"])
        self.assertGreater(len(att["gaps"]), 0)


if __name__ == "__main__":
    unittest.main()
