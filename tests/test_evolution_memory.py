import json
import os
import shutil
import sqlite3
import tempfile
import unittest

from omnia_dev_engine.trust_core_v1.evolution_memory import (
    ENTRY_CYCLE,
    GENESIS,
    LESSON_FAILURE,
    LESSON_OBSERVATION,
    LESSON_SUCCESS,
    OUTCOME_COMPLETED,
    OUTCOME_HALTED,
    EvolutionMemory,
    EvolutionMemoryError,
)
from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner


class TestRecordAndQuery(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="omnia90-")
        self.db = os.path.join(self.tmp, "em.sqlite3")
        self.signer = ReceiptSigner(b"a" * 32)
        self.mem = EvolutionMemory(self.db, self.signer)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_record_completed_cycle_and_query(self):
        e = self.mem.record_cycle(
            "cyc-1", "DRY-RUN", OUTCOME_COMPLETED,
            transition_count=4, receipt_count=3,
            stage_digests={"DISCOVER": "aa", "PROPOSE": "bb"})
        self.assertEqual(e.entry_type, ENTRY_CYCLE)
        self.assertEqual(e.entry_hash, e.compute_hash())
        cyc = self.mem.cycles()
        self.assertEqual(len(cyc), 1)
        self.assertEqual(cyc[0]["cycle_id"], "cyc-1")
        self.assertEqual(cyc[0]["data"]["outcome"], OUTCOME_COMPLETED)

    def test_record_halted_cycle_requires_reason(self):
        with self.assertRaises(EvolutionMemoryError) as ctx:
            self.mem.record_cycle("cyc-h", "LIVE", OUTCOME_HALTED,
                                  failed_stage="EXECUTE")
        self.assertEqual(str(ctx.exception), "HALT_REQUIRES_REASON")
        self.mem.record_cycle("cyc-h", "LIVE", OUTCOME_HALTED,
                              failed_stage="EXECUTE",
                              fail_reason="APPROVAL_DENIED")
        cyc = self.mem.cycles()
        self.assertEqual(cyc[0]["data"]["fail_reason"],
                         "APPROVAL_DENIED")

    def test_duplicate_cycle_refused(self):
        self.mem.record_cycle("cyc-1", "DRY-RUN", OUTCOME_COMPLETED)
        with self.assertRaises(EvolutionMemoryError) as ctx:
            self.mem.record_cycle("cyc-1", "DRY-RUN", OUTCOME_COMPLETED)
        self.assertEqual(str(ctx.exception), "CYCLE_ALREADY_RECORDED")

    def test_cycle_validation(self):
        with self.assertRaises(EvolutionMemoryError):
            self.mem.record_cycle("", "DRY-RUN", OUTCOME_COMPLETED)
        with self.assertRaises(EvolutionMemoryError):
            self.mem.record_cycle("c", "DRY-RUN", "WHATEVER")
        with self.assertRaises(EvolutionMemoryError):
            self.mem.record_cycle("c", "DRY-RUN", OUTCOME_COMPLETED,
                                  transition_count=-1)
        with self.assertRaises(EvolutionMemoryError):
            self.mem.record_cycle("c", "DRY-RUN", OUTCOME_COMPLETED,
                                  stage_digests={"D": 5})

    def test_lesson_requires_known_cycle(self):
        with self.assertRaises(EvolutionMemoryError) as ctx:
            self.mem.record_lesson("ghost", LESSON_FAILURE, "x")
        self.assertEqual(str(ctx.exception), "UNKNOWN_CYCLE")

    def test_lesson_validation(self):
        self.mem.record_cycle("cyc-1", "DRY-RUN", OUTCOME_COMPLETED)
        with self.assertRaises(EvolutionMemoryError) as ctx:
            self.mem.record_lesson("cyc-1", "RUMOR", "x")
        self.assertEqual(str(ctx.exception), "LESSON_KIND_INVALID")
        with self.assertRaises(EvolutionMemoryError) as ctx:
            self.mem.record_lesson("cyc-1", LESSON_SUCCESS, "   ")
        self.assertEqual(str(ctx.exception), "LESSON_TEXT_EMPTY")

    def test_lessons_queries_and_stats(self):
        self.mem.record_cycle("c1", "LIVE", OUTCOME_HALTED,
                              fail_reason="APPROVAL_DENIED")
        self.mem.record_cycle("c2", "DRY-RUN", OUTCOME_COMPLETED)
        self.mem.record_lesson("c1", LESSON_FAILURE,
                               "llama-3.3-70b:free delisted")
        self.mem.record_lesson("c1", LESSON_OBSERVATION,
                               "reasoning model needs max_tokens>=400")
        self.mem.record_lesson("c2", LESSON_SUCCESS, "dry run green")
        self.assertEqual(
            len(self.mem.lessons(cycle_id="c1")), 2)
        self.assertEqual(
            len(self.mem.lessons(kind=LESSON_FAILURE)), 1)
        self.assertEqual(
            self.mem.lessons(kind=LESSON_FAILURE)[0]["data"]["text"],
            "llama-3.3-70b:free delisted")
        self.assertEqual(
            self.mem.lessons(limit=1)[0]["data"]["text"],
            "dry run green")  # newest first
        self.assertEqual(self.mem.stats(),
                         {"cycles": 2, "completed": 1, "halted": 1,
                          "lessons": 3})


class TestChainIntegrity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="omnia90c-")
        self.db = os.path.join(self.tmp, "em.sqlite3")
        self.signer = ReceiptSigner(b"a" * 32)
        self.mem = EvolutionMemory(self.db, self.signer)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_empty_memory_chain_valid(self):
        v = self.mem.verify_chain()
        self.assertTrue(v["valid"])
        self.assertEqual(v["entries"], 0)

    def test_first_entry_links_genesis(self):
        e = self.mem.record_cycle("c1", "DRY-RUN", OUTCOME_COMPLETED)
        self.assertEqual(e.prev_hash, GENESIS)

    def test_chain_valid_after_mixed_entries(self):
        self.mem.record_cycle("c1", "LIVE", OUTCOME_HALTED,
                              fail_reason="APPROVAL_DENIED")
        self.mem.record_lesson("c1", LESSON_FAILURE, "lesson one")
        self.mem.record_cycle("c2", "DRY-RUN", OUTCOME_COMPLETED)
        self.mem.record_lesson("c2", LESSON_SUCCESS, "lesson two")
        v = self.mem.verify_chain()
        self.assertTrue(v["valid"])
        self.assertEqual(v["entries"], 4)

    def test_reopen_persists_and_reverifies(self):
        self.mem.record_cycle("c1", "DRY-RUN", OUTCOME_COMPLETED)
        self.mem.record_lesson("c1", LESSON_SUCCESS, "persisted")
        mem2 = EvolutionMemory(self.db, self.signer)
        self.assertTrue(mem2.verify_chain()["valid"])
        self.assertEqual(len(mem2.cycles()), 1)
        self.assertEqual(len(mem2.lessons()), 1)

    def test_payload_tamper_detected(self):
        self.mem.record_cycle("c1", "DRY-RUN", OUTCOME_COMPLETED)
        con = sqlite3.connect(self.db)
        con.execute("UPDATE em_entries SET payload_json = ?"
                    " WHERE cycle_id = 'c1'",
                    (json.dumps({"forged": True}),))
        con.commit()
        con.close()
        v = self.mem.verify_chain()
        self.assertFalse(v["valid"])
        self.assertEqual(v["reason"], "HASH_MISMATCH")

    def test_signature_tamper_detected(self):
        self.mem.record_cycle("c1", "DRY-RUN", OUTCOME_COMPLETED)
        con = sqlite3.connect(self.db)
        con.execute("UPDATE em_entries SET signature = ?"
                    " WHERE cycle_id = 'c1'", ("deadbeef",))
        con.commit()
        con.close()
        v = self.mem.verify_chain()
        self.assertFalse(v["valid"])
        self.assertEqual(v["reason"], "SIGNATURE_INVALID")

    def test_wrong_signer_cannot_validate_history(self):
        self.mem.record_cycle("c1", "DRY-RUN", OUTCOME_COMPLETED)
        mem2 = EvolutionMemory(self.db, ReceiptSigner(b"f" * 32))
        v = mem2.verify_chain()
        self.assertFalse(v["valid"])
        self.assertEqual(v["reason"], "SIGNATURE_INVALID")


class TestConstructor(unittest.TestCase):
    def test_validation(self):
        signer = ReceiptSigner(b"a" * 32)
        with self.assertRaises(ValueError):
            EvolutionMemory("", signer)
        with self.assertRaises(ValueError):
            EvolutionMemory("   ", signer)
        with self.assertRaises(ValueError):
            EvolutionMemory("/tmp/omnia90-x/em.db", "not-a-signer")


if __name__ == "__main__":
    unittest.main()
