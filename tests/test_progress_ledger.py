import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, "/tmp/omnia")

from omnia_dev_engine.trust_core_v1.progress_ledger import (
    ENTRY_CYCLE_COMPLETE,
    ENTRY_CYCLE_START,
    ENTRY_REPLAN,
    ENTRY_STEP,
    ProgressLedger,
    ProgressLedgerError,
)
from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner


DIGEST = "a" * 64


class TestLedger(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="omnia93-")
        self.signer = ReceiptSigner(b"p" * 32)
        self.led = ProgressLedger(
            os.path.join(self.tmp, "pl.sqlite3"), self.signer)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_begin_cycle_happy_path(self):
        e = self.led.begin_cycle("c-1", DIGEST, "ship the thing")
        self.assertEqual(e.entry_type, ENTRY_CYCLE_START)
        self.assertEqual(e.prev_hash, "0" * 64)
        self.assertEqual(self.led.cycle_state("c-1")["status"], "OPEN")
        self.assertEqual(self.led.cycle_state("c-1")["task_digest"],
                         DIGEST)

    def test_step_recorded_and_counted(self):
        self.led.begin_cycle("c-1", DIGEST, "obj")
        self.led.record_step("c-1", "ran simulated eval",
                             receipt_ref="rcpt-1")
        self.led.record_step("c-1", "parsed results")
        st = self.led.cycle_state("c-1")
        self.assertEqual(st["steps"], 2)
        self.assertEqual(st["status"], "OPEN")

    def test_complete_cycle_closes(self):
        self.led.begin_cycle("c-1", DIGEST, "obj")
        self.led.record_step("c-1", "step 1")
        e = self.led.complete_cycle("c-1", "done, 10/10 green")
        self.assertEqual(e.entry_type, ENTRY_CYCLE_COMPLETE)
        self.assertEqual(self.led.cycle_state("c-1")["status"], "CLOSED")

    def test_cycle_id_cannot_be_reused(self):
        self.led.begin_cycle("c-1", DIGEST, "obj")
        self.led.complete_cycle("c-1", "done")
        with self.assertRaises(ProgressLedgerError) as ctx:
            self.led.begin_cycle("c-1", DIGEST, "again")
        self.assertEqual(str(ctx.exception), "CYCLE_ID_ALREADY_USED")

    def test_begin_cycle_validation(self):
        with self.assertRaises(ProgressLedgerError):
            self.led.begin_cycle("", DIGEST, "obj")
        with self.assertRaises(ProgressLedgerError):
            self.led.begin_cycle("c-1", "short", "obj")
        with self.assertRaises(ProgressLedgerError):
            self.led.begin_cycle("c-1", "Z" * 64, "obj")
        with self.assertRaises(ProgressLedgerError):
            self.led.begin_cycle("c-1", DIGEST, "  ")

    def test_step_on_unknown_or_closed_cycle_refused(self):
        with self.assertRaises(ProgressLedgerError) as ctx:
            self.led.record_step("ghost", "s")
        self.assertEqual(str(ctx.exception), "CYCLE_NOT_OPEN")
        self.led.begin_cycle("c-1", DIGEST, "obj")
        self.led.complete_cycle("c-1", "done")
        with self.assertRaises(ProgressLedgerError) as ctx:
            self.led.record_step("c-1", "late step")
        self.assertEqual(str(ctx.exception), "CYCLE_NOT_OPEN")

    def test_step_description_required(self):
        self.led.begin_cycle("c-1", DIGEST, "obj")
        with self.assertRaises(ProgressLedgerError):
            self.led.record_step("c-1", "   ")

    def test_complete_requires_summary(self):
        self.led.begin_cycle("c-1", DIGEST, "obj")
        with self.assertRaises(ProgressLedgerError):
            self.led.complete_cycle("c-1", "")

    def test_replan_is_first_class_event(self):
        self.led.begin_cycle("c-1", DIGEST, "obj")
        e = self.led.request_replan("c-1", "provider stalled twice")
        self.assertEqual(e.entry_type, ENTRY_REPLAN)
        self.assertEqual(e.data["replan_index"], 1)
        self.assertEqual(self.led.cycle_state("c-1")["replans"], 1)

    def test_replan_budget_enforced(self):
        led = ProgressLedger(
            os.path.join(self.tmp, "pl2.sqlite3"), self.signer,
            max_replans_per_cycle=2)
        led.begin_cycle("c-1", DIGEST, "obj")
        led.request_replan("c-1", "r1")
        led.request_replan("c-1", "r2")
        with self.assertRaises(ProgressLedgerError) as ctx:
            led.request_replan("c-1", "r3")
        self.assertEqual(str(ctx.exception), "REPLAN_BUDGET_EXHAUSTED")
        # closing the cycle (human path) still works after exhaustion
        led.complete_cycle("c-1", "escalated and closed")
        self.assertEqual(led.cycle_state("c-1")["status"], "CLOSED")

    def test_replan_requires_reason(self):
        self.led.begin_cycle("c-1", DIGEST, "obj")
        with self.assertRaises(ProgressLedgerError):
            self.led.request_replan("c-1", "")

    def test_verify_chain_detects_tamper(self):
        self.led.begin_cycle("c-1", DIGEST, "obj")
        self.led.record_step("c-1", "honest step")
        self.assertTrue(self.led.verify_chain()["valid"])
        c = sqlite3.connect(os.path.join(self.tmp, "pl.sqlite3"))
        c.execute("UPDATE pl_entries SET payload_json = "
                  "REPLACE(payload_json, 'honest', 'forged')")
        c.commit()
        c.close()
        v = self.led.verify_chain()
        self.assertFalse(v["valid"])
        self.assertEqual(v["reason"], "HASH_MISMATCH")

    def test_verify_chain_detects_chain_break(self):
        self.led.begin_cycle("c-1", DIGEST, "obj")
        self.led.record_step("c-1", "s1")
        c = sqlite3.connect(os.path.join(self.tmp, "pl.sqlite3"))
        c.execute("DELETE FROM pl_entries WHERE seq = 1")
        c.commit()
        c.close()
        v = self.led.verify_chain()
        self.assertFalse(v["valid"])
        self.assertEqual(v["reason"], "CHAIN_BREAK")

    def test_verify_chain_detects_signature_tamper(self):
        self.led.begin_cycle("c-1", DIGEST, "obj")
        c = sqlite3.connect(os.path.join(self.tmp, "pl.sqlite3"))
        c.execute("UPDATE pl_entries SET signature = ?",
                  ("f" * 128,))
        c.commit()
        c.close()
        v = self.led.verify_chain()
        self.assertFalse(v["valid"])
        self.assertEqual(v["reason"], "SIGNATURE_INVALID")

    def test_entries_filter_by_cycle(self):
        self.led.begin_cycle("c-1", DIGEST, "obj1")
        self.led.begin_cycle("c-2", DIGEST, "obj2")
        self.led.record_step("c-1", "s")
        self.assertEqual(len(self.led.entries("c-1")), 2)
        self.assertEqual(len(self.led.entries()), 3)

    def test_stats(self):
        self.led.begin_cycle("c-1", DIGEST, "o1")
        self.led.begin_cycle("c-2", DIGEST, "o2")
        self.led.record_step("c-1", "s")
        self.led.request_replan("c-1", "r")
        self.led.complete_cycle("c-1", "done")
        s = self.led.stats()
        self.assertEqual(s["cycles_started"], 2)
        self.assertEqual(s["cycles_closed"], 1)
        self.assertEqual(s["cycles_open"], 1)
        self.assertEqual(s["steps"], 1)
        self.assertEqual(s["replans"], 1)

    def test_constructor_validation(self):
        with self.assertRaises(ValueError):
            ProgressLedger("", self.signer)
        with self.assertRaises(ValueError):
            ProgressLedger("  ", self.signer)
        with self.assertRaises(ValueError):
            ProgressLedger(os.path.join(self.tmp, "x.db"),
                           "not-a-signer")
        with self.assertRaises(ValueError):
            ProgressLedger(os.path.join(self.tmp, "x.db"),
                           self.signer, max_replans_per_cycle=0)

    def test_entries_are_frozen(self):
        self.led.begin_cycle("c-1", DIGEST, "obj")
        e = self.led.entries("c-1")[0]
        with self.assertRaises(AttributeError):
            e.entry_type = "FORGED"


class TestEndToEnd(unittest.TestCase):
    """The Magentic-style story, now governed: stall -> budgeted replan
    -> completion, all signed and tamper-evident."""

    def test_full_cycle_with_replan(self):
        tmp = tempfile.mkdtemp(prefix="omnia93e2e-")
        try:
            signer = ReceiptSigner(b"q" * 32)
            led = ProgressLedger(
                os.path.join(tmp, "pl.sqlite3"), signer,
                max_replans_per_cycle=3)
            led.begin_cycle("cycle-42", DIGEST,
                            "substantiate rp-1 then dispatch")
            led.record_step("cycle-42", "discovery returned 2 proposals",
                            receipt_ref="rcpt-disc-1")
            led.record_step("cycle-42", "simulated eval failed to run")
            led.request_replan("cycle-42", "eval harness misconfigured")
            led.record_step("cycle-42", "re-ran eval, 0.85 vs 0.70",
                            receipt_ref="rcpt-eval-9")
            led.complete_cycle("cycle-42", "rp-1 substantiated; "
                                           "dispatch plan issued")
            self.assertTrue(led.verify_chain()["valid"])
            st = led.cycle_state("cycle-42")
            self.assertEqual(st["status"], "CLOSED")
            self.assertEqual(st["steps"], 3)
            self.assertEqual(st["replans"], 1)
            types = [e["entry_type"] for e in led.entries("cycle-42")]
            self.assertEqual(types, [ENTRY_CYCLE_START, ENTRY_STEP,
                                     ENTRY_STEP, ENTRY_REPLAN,
                                     ENTRY_STEP,
                                     ENTRY_CYCLE_COMPLETE])
            self.assertEqual(led.stats()["cycles_closed"], 1)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
