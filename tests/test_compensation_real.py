import os
import shutil
import tempfile
import unittest

from omnia_dev_engine.trust_core_v1.compensation_real import (
    FILE_APPEND,
    FILE_CREATE,
    FILE_DELETE,
    FILE_WRITE,
    CompensationRealError,
    RealFileCompensator,
    verify_record,
)
from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner


class TestRealFileCompensator(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="omnia89b-")
        self.signer = ReceiptSigner(b"a" * 32)
        self.comp = RealFileCompensator(self.root, self.signer)
        self.paths = [self.root]
    def tearDown(self):
        for p in self.paths:
            if os.path.exists(p):
                shutil.rmtree(p, ignore_errors=True)

    def _read(self, name):
        with open(os.path.join(self.root, name), "rb") as f:
            return f.read()

    def test_create_then_real_undo_removes_file(self):
        rec = self.comp.execute(FILE_CREATE, "a.txt", b"hello")
        self.assertTrue(os.path.exists(os.path.join(self.root, "a.txt")))
        self.assertTrue(verify_record(rec, self.signer)["valid"])
        self.comp.compensate(rec)
        self.assertFalse(os.path.exists(os.path.join(self.root, "a.txt")))

    def test_write_then_real_undo_restores_prior_content(self):
        self.comp.execute(FILE_CREATE, "a.txt", b"old")
        w = self.comp.execute(FILE_WRITE, "a.txt", b"NEW-CONTENT")
        self.assertEqual(self._read("a.txt"), b"NEW-CONTENT")
        self.comp.compensate(w)
        self.assertEqual(self._read("a.txt"), b"old")

    def test_append_then_real_undo_truncates(self):
        self.comp.execute(FILE_CREATE, "a.txt", b"head|")
        ap = self.comp.execute(FILE_APPEND, "a.txt", b"tail")
        self.assertEqual(self._read("a.txt"), b"head|tail")
        self.comp.compensate(ap)
        self.assertEqual(self._read("a.txt"), b"head|")

    def test_delete_then_real_undo_restores_deleted_file(self):
        self.comp.execute(FILE_CREATE, "a.txt", b"precious")
        d = self.comp.execute(FILE_DELETE, "a.txt")
        self.assertFalse(os.path.exists(os.path.join(self.root, "a.txt")))
        self.comp.compensate(d)
        self.assertEqual(self._read("a.txt"), b"precious")


if __name__ == "__main__":
    unittest.main()


class TestFailClosed(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="omnia89bfc-")
        self.signer = ReceiptSigner(b"a" * 32)
        self.comp = RealFileCompensator(self.root, self.signer)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_path_escape_refused_and_no_effect(self):
        with self.assertRaises(CompensationRealError) as ctx:
            self.comp.execute(FILE_CREATE, "../outside.txt", b"x")
        self.assertEqual(str(ctx.exception), "PATH_ESCAPES_SANDBOX")
        outside = os.path.join(os.path.dirname(self.root), "outside.txt")
        self.assertFalse(os.path.exists(outside))
        with self.assertRaises(CompensationRealError) as ctx:
            self.comp.execute(FILE_CREATE, "/etc/omnia-evil.txt", b"x")
        self.assertEqual(str(ctx.exception), "PATH_ESCAPES_SANDBOX")
        self.assertFalse(os.path.exists("/etc/omnia-evil.txt"))

    def test_non_invertible_action_refused(self):
        with self.assertRaises(CompensationRealError) as ctx:
            self.comp.execute("GPU_DESTROY_CLUSTER", "x.bin", b"x")
        self.assertEqual(str(ctx.exception),
                         "ACTION_NOT_INVERTIBLE:GPU_DESTROY_CLUSTER")
    def test_tampered_record_refused_nothing_undone(self):
        rec = self.comp.execute(FILE_CREATE, "t.txt", b"data")
        from dataclasses import replace
        forged = replace(rec, path=rec.path + ".x")
        with self.assertRaises(CompensationRealError) as ctx:
            self.comp.compensate(forged)
        self.assertEqual(str(ctx.exception), "RECORD_TAMPERED")
        self.assertTrue(os.path.exists(rec.path))
        wrong_signer_comp = RealFileCompensator(
            self.root, ReceiptSigner(b"f" * 32))
        with self.assertRaises(CompensationRealError):
            wrong_signer_comp.compensate(rec)
        self.assertTrue(os.path.exists(rec.path))

    def test_replay_double_compensate_is_idempotent_for_create(self):
        rec = self.comp.execute(FILE_CREATE, "t.txt", b"data")
        self.comp.compensate(rec)
        self.assertFalse(os.path.exists(rec.path))
        self.comp.compensate(rec)  # already gone — must not explode
        self.assertFalse(os.path.exists(rec.path))

    def test_constructor_validation(self):
        with self.assertRaises(ValueError):
            RealFileCompensator("", self.signer)
        with self.assertRaises(ValueError):
            RealFileCompensator(self.root, "not-a-signer")

    def test_double_create_refused(self):
        self.comp.execute(FILE_CREATE, "t.txt", b"one")
        with self.assertRaises(CompensationRealError) as ctx:
            self.comp.execute(FILE_CREATE, "t.txt", b"two")
        self.assertEqual(str(ctx.exception), "TARGET_ALREADY_EXISTS")
