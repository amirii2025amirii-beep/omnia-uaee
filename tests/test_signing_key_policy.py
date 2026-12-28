"""Behavioral tests for the 2026-12-28 signing-key policy (fail-closed)."""
import json, os, stat, unittest
from pathlib import Path
from unittest import mock

from omnia_dev_engine.trust_core_v1 import receipt_signing
from omnia_dev_engine.trust_core_v1.key_rotation import key_id
from omnia_dev_engine.trust_core_v1.receipt_signing import (
    ReceiptSigner, SigningKeyPolicyError, _load_or_create_key)


class TestSigningKeyPolicy(unittest.TestCase):
    def test_env_key_returned_as_is_no_files(self):
        with (
            mock.patch.dict(os.environ, {"OMNIA_SIGNING_KEY": "env-secret"}),
            mock.patch.object(receipt_signing, "DEFAULT_KEY_PATH",
                              Path("/nonexistent-noise-dir/k.key")),
        ):
            self.assertEqual(_load_or_create_key(), b"env-secret")

    def test_created_key_0600_with_key_id_receipt(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            rd = tdp / "receipts"; rd.mkdir()
            kp = tdp / "sub" / "k.key"
            env = {k: v for k, v in os.environ.items() if k != "OMNIA_SIGNING_KEY"}
            env["OMNIA_RECEIPT_DIR"] = str(rd)
            with (
                mock.patch.dict(os.environ, env, clear=True),
                mock.patch.object(receipt_signing, "DEFAULT_KEY_PATH", kp),
            ):
                key = _load_or_create_key()
            self.assertEqual(len(key), 32)
            self.assertEqual(stat.S_IMODE(kp.stat().st_mode), 0o600)
            receipts = sorted(rd.glob("signing_key_receipt_*.json"))
            self.assertEqual(len(receipts), 1)
            self.assertEqual(stat.S_IMODE(receipts[-1].stat().st_mode), 0o600)
            data = json.loads(receipts[-1].read_text())
            self.assertEqual(data["event"], "signing_key_created")
            self.assertEqual(data["key_id"], key_id(key))
            self.assertNotIn(key.hex(), receipts[-1].read_text())

    def test_existing_0600_key_loads(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            kp = Path(td) / "k.key"
            kp.write_bytes(b"k" * 32)
            kp.chmod(0o600)
            env = {k: v for k, v in os.environ.items() if k != "OMNIA_SIGNING_KEY"}
            with (
                mock.patch.dict(os.environ, env, clear=True),
                mock.patch.object(receipt_signing, "DEFAULT_KEY_PATH", kp),
            ):
                self.assertEqual(_load_or_create_key(), b"k" * 32)

    def test_bad_mode_fails_closed(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            kp = Path(td) / "k.key"
            kp.write_bytes(b"k" * 32)
            kp.chmod(0o644)
            env = {k: v for k, v in os.environ.items() if k != "OMNIA_SIGNING_KEY"}
            with (
                mock.patch.dict(os.environ, env, clear=True),
                mock.patch.object(receipt_signing, "DEFAULT_KEY_PATH", kp),
            ):
                with self.assertRaises(SigningKeyPolicyError) as cm:
                    _load_or_create_key()
            self.assertTrue(str(cm.exception).startswith("KEY_FILE_BAD_MODE"))

    def test_signer_key_id_property(self):
        self.assertEqual(ReceiptSigner(key=b"K" * 32).key_id, key_id(b"K" * 32))


if __name__ == "__main__":
    unittest.main()
