"""Phase 94D tests: rotation-aware signing keyring + alg migration."""
import importlib.util
import os
import stat
import sys
import tempfile
import unittest

sys.path.insert(0, "/tmp/omnia")

from omnia_dev_engine.trust_core_v1.key_rotation import (
    KeyRotationError, KeyRing, init_keyring, key_id, load_keyring,
    rotate_key)
from omnia_dev_engine.trust_core_v1 import key_rotation as kr
from omnia_dev_engine.trust_core_v1 import receipt_signing as rs
from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner


def _tmpdir() -> str:
    return tempfile.mkdtemp(prefix="omnia94d-")


def _write(path: str, data: bytes, mode: int = 0o600) -> None:
    with open(path, "wb") as fh:
        fh.write(data)
    os.chmod(path, mode)


class TestKeyRotation(unittest.TestCase):
    def test_init_and_roundtrip(self):
        base = _tmpdir()
        kid = init_keyring(base)
        self.assertEqual(kid, key_id(
            open(os.path.join(base, "primary.key"), "rb").read().strip()))
        self.assertEqual(
            stat.S_IMODE(os.stat(os.path.join(base, "primary.key")).st_mode),
            0o600)
        ring = load_keyring(base)
        alg, sig = ring.sign("receipt-1")
        res = ring.verify("receipt-1", alg, sig)
        self.assertTrue(res["valid"])
        self.assertEqual(res["key_slot"], "primary")

    def test_init_refuses_existing(self):
        base = _tmpdir()
        init_keyring(base)
        with self.assertRaises(KeyRotationError) as ctx:
            init_keyring(base)
        self.assertEqual(ctx.exception.args[0], "PRIMARY_ALREADY_EXISTS")

    def test_load_missing_primary_fails_closed(self):
        with self.assertRaises(KeyRotationError) as ctx:
            load_keyring(_tmpdir())
        self.assertEqual(ctx.exception.args[0], "KEY_FILE_MISSING")

    def test_bad_mode_fails_closed(self):
        base = _tmpdir()
        _write(os.path.join(base, "primary.key"), b"K" * 32, mode=0o644)
        with self.assertRaises(KeyRotationError) as ctx:
            load_keyring(base)
        self.assertEqual(ctx.exception.args[0], "KEY_BAD_MODE")

    def test_rotation_old_receipt_still_verifies(self):
        base = _tmpdir()
        init_keyring(base, b"A" * 32)
        ring = load_keyring(base)
        alg, sig = ring.sign("receipt-2")
        rec = rotate_key(base, b"B" * 32)
        self.assertEqual(rec["old_key_id"], key_id(b"A" * 32))
        ring2 = load_keyring(base)
        # old receipt (signed by retired key) still verifies
        res = ring2.verify("receipt-2", alg, sig)
        self.assertTrue(res["valid"])
        self.assertEqual(res["key_slot"], "retired:0")
        # new signatures use the new key
        alg2, sig2 = ring2.sign("receipt-3")
        self.assertEqual(ring2.verify("receipt-3", alg2, sig2)["key_slot"],
                         "primary")
        # unknown signature fails closed
        self.assertFalse(ring2.verify("receipt-2", alg, "00" * 32)["valid"])

    def test_rotation_refuses_reuse(self):
        base = _tmpdir()
        init_keyring(base, b"A" * 32)
        rotate_key(base, b"B" * 32)
        with self.assertRaises(KeyRotationError) as ctx:
            rotate_key(base, b"A" * 32)
        self.assertEqual(ctx.exception.args[0], "KEY_REUSE")
        with self.assertRaises(KeyRotationError) as ctx:
            rotate_key(base, b"B" * 32)
        self.assertEqual(ctx.exception.args[0], "KEY_REUSE")

    def test_chain_of_three(self):
        base = _tmpdir()
        init_keyring(base, b"A" * 32)
        alg_a, sig_a = load_keyring(base).sign("r-a")
        rotate_key(base, b"B" * 32)
        alg_b, sig_b = load_keyring(base).sign("r-b")
        rotate_key(base, b"C" * 32)
        ring = load_keyring(base)
        self.assertEqual(len(ring._retired), 2)
        self.assertEqual(ring.verify("r-a", alg_a, sig_a)["key_slot"],
                         "retired:0")
        self.assertEqual(ring.verify("r-b", alg_b, sig_b)["key_slot"],
                         "retired:1")
        alg_c, sig_c = ring.sign("r-c")
        self.assertEqual(ring.verify("r-c", alg_c, sig_c)["key_slot"],
                         "primary")

    def test_bad_length_fails_closed(self):
        base = _tmpdir()
        init_keyring(base, b"A" * 32)
        with self.assertRaises(KeyRotationError) as ctx:
            rotate_key(base, b"short")
        self.assertEqual(ctx.exception.args[0], "KEY_BAD_LENGTH")

    def test_alg_migration_dual_alg(self):
        """DEVICE-PATH sim: after Ed25519 migration the SAME key must
        still verify its own legacy HMAC receipts (94D dual-schedule
        fix; pre-fix this raised AttributeError instead of verifying).
        """
        import hashlib
        import hmac as pyhmac
        legacy_key = b"L" * 32
        hmac_key = hashlib.sha256(b"omnia-hmac-expand:" + legacy_key).digest()
        legacy_hmac = pyhmac.new(hmac_key, b"receipt-legacy",
                                 hashlib.sha256).hexdigest()

        class _Bad(Exception):
            pass

        class _VK:
            def __init__(self, seed):
                self._seed = seed

            def verify(self, msg, sig):
                want = pyhmac.new(self._seed, b"ed25519-sim:" + msg,
                                  hashlib.sha256).digest()[:64]
                if not pyhmac.compare_digest(want, sig):
                    raise _Bad("bad sim signature")

        class _SK:
            def __init__(self, seed):
                self._seed = seed
                self.verify_key = _VK(seed)

            def sign(self, msg):
                class _R:
                    pass
                r = _R()
                r.signature = pyhmac.new(self._seed, b"ed25519-sim:" + msg,
                                         hashlib.sha256).digest()[:64]
                return r

        orig = (rs.HAVE_ED25519,
                getattr(rs, "_NaclSigningKey", None),
                getattr(rs, "_BadSignatureError", None))
        rs.HAVE_ED25519 = True
        rs._NaclSigningKey = _SK
        rs._BadSignatureError = _Bad
        try:
            migrated = ReceiptSigner(legacy_key)
            self.assertEqual(migrated.alg, rs.ALG_ED25519)
            # legacy HMAC receipt of the SAME key still verifies:
            self.assertTrue(migrated.verify("receipt-legacy", rs.ALG_HMAC,
                                            legacy_hmac))
            # different key fails closed:
            self.assertFalse(ReceiptSigner(b"N" * 32).verify(
                "receipt-legacy", rs.ALG_HMAC, legacy_hmac))
            # Ed25519 roundtrip works:
            alg, sig = migrated.sign("receipt-ed")
            self.assertEqual(alg, rs.ALG_ED25519)
            self.assertTrue(migrated.verify("receipt-ed", alg, sig))
            self.assertFalse(migrated.verify("receipt-ed", alg, "00" * 64))
        finally:
            (rs.HAVE_ED25519, rs._NaclSigningKey,
             rs._BadSignatureError) = orig

    def test_keyring_verify_reports_slots(self):
        ring = KeyRing(ReceiptSigner(b"A" * 32),
                       [ReceiptSigner(b"B" * 32)])
        alg, sig = ring.sign("m")
        self.assertEqual(ring.verify("m", alg, sig)["key_slot"], "primary")
        alg_b, sig_b = ring._retired[0].sign("m2")
        res = ring.verify("m2", alg_b, sig_b)
        self.assertEqual(res["key_slot"], "retired:0")
        self.assertFalse(ring.verify("m2", alg, "ff" * 32)["valid"])


if __name__ == "__main__":
    unittest.main()
