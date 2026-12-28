"""Queue step 049: keyring --adopt-from + explicit CLI (docstring contract, Phase 94D)."""
from __future__ import annotations

import io
import os
import stat
import unittest
from contextlib import redirect_stdout
from tempfile import TemporaryDirectory

from omnia_dev_engine.trust_core_v1.key_rotation import (
    KeyRotationError,
    adopt_from,
    init_keyring,
    key_id,
    load_keyring,
    _cli,
)


def _random_key() -> bytes:
    """32 random bytes WITHOUT whitespace: _read_key strips the file
    content, so a key with a leading/trailing whitespace byte would
    legitimately read back differently (existing strip contract)."""
    ws = b" \t\r\n\x0b\x0c"
    while True:
        raw = os.urandom(64)
        key = bytes(b for b in raw if b not in ws)[:32]
        if len(key) == 32:
            return key


class KeyringAdoptTests(unittest.TestCase):
    """adopt_from: fail-closed adoption of an existing 0600 key file."""

    def test_adopt_happy_path_signs_and_source_untouched(self) -> None:
        with TemporaryDirectory() as td:
            src = os.path.join(td, "receipt_signing.key")
            key = _random_key()
            with open(src, "wb") as fh:
                fh.write(key)
            os.chmod(src, 0o600)
            base = os.path.join(td, "keyring")
            kid = adopt_from(base, src)
            self.assertEqual(kid, key_id(key))
            self.assertEqual(stat.S_IMODE(os.stat(src).st_mode), 0o600)
            with open(src, "rb") as fh:
                self.assertEqual(fh.read(), key)
            ring = load_keyring(base)
            alg, sig = ring.sign("adopted-1")
            self.assertTrue(ring.verify("adopted-1", alg, sig)["valid"])
            self.assertEqual(ring.verify("adopted-1", alg, sig)["key_slot"],
                             "primary")
            self.assertTrue(os.path.isdir(os.path.join(base, "retired")))

    def test_adopt_refuses_existing_primary(self) -> None:
        with TemporaryDirectory() as td:
            src = os.path.join(td, "other.key")
            with open(src, "wb") as fh:
                fh.write(os.urandom(32))
            os.chmod(src, 0o600)
            base = os.path.join(td, "keyring")
            kid = init_keyring(base)
            with self.assertRaises(KeyRotationError) as ctx:
                adopt_from(base, src)
            self.assertIn("PRIMARY_ALREADY_EXISTS", str(ctx.exception))
            ring = load_keyring(base)
            alg, sig = ring.sign("still-old")
            ring.verify("still-old", alg, sig)
            self.assertEqual(
                key_id(open(os.path.join(base, "primary.key"), "rb").read().strip()),
                kid)

    def test_adopt_source_bad_mode_fails_closed(self) -> None:
        with TemporaryDirectory() as td:
            src = os.path.join(td, "loose.key")
            with open(src, "wb") as fh:
                fh.write(os.urandom(32))
            os.chmod(src, 0o644)
            base = os.path.join(td, "keyring")
            with self.assertRaises(KeyRotationError) as ctx:
                adopt_from(base, src)
            self.assertIn("KEY_BAD_MODE", str(ctx.exception))
            self.assertFalse(os.path.exists(base))

    def test_adopt_source_missing_fails_closed(self) -> None:
        with TemporaryDirectory() as td:
            base = os.path.join(td, "keyring")
            with self.assertRaises(KeyRotationError) as ctx:
                adopt_from(base, os.path.join(td, "nope.key"))
            self.assertIn("KEY_FILE_MISSING", str(ctx.exception))
            self.assertFalse(os.path.exists(base))

    def test_adopt_source_short_key_fails_closed(self) -> None:
        with TemporaryDirectory() as td:
            src = os.path.join(td, "short.key")
            with open(src, "wb") as fh:
                fh.write(os.urandom(8))
            os.chmod(src, 0o600)
            base = os.path.join(td, "keyring")
            with self.assertRaises(KeyRotationError) as ctx:
                adopt_from(base, src)
            self.assertIn("KEY_BAD_LENGTH", str(ctx.exception))
            self.assertFalse(os.path.exists(base))


class KeyringCliTests(unittest.TestCase):
    """_cli: explicit --init / --adopt-from contract; never prints key material."""

    def test_cli_init_then_adopt_with_dir(self) -> None:
        with TemporaryDirectory() as td:
            base = os.path.join(td, "kr_init")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = _cli(["--dir", base, "--init"])
            self.assertEqual(rc, 0)
            self.assertTrue(buf.getvalue().startswith("KEYRING_INIT_OK:"))
            src = os.path.join(td, "source.key")
            key = _random_key()
            with open(src, "wb") as fh:
                fh.write(key)
            os.chmod(src, 0o600)
            base2 = os.path.join(td, "kr_adopt")
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = _cli(["--dir", base2, "--adopt-from", src])
            self.assertEqual(rc2, 0)
            self.assertEqual(buf2.getvalue().strip(),
                             "KEYRING_ADOPT_OK:%s" % key_id(key))

    def test_cli_unknown_arg_rc2(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = _cli(["--frobnicate"])
        self.assertEqual(rc, 2)
        self.assertIn("UNKNOWN_ARG:--frobnicate", buf.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=2)
