#!/usr/bin/env bash
# 049 (self-contained): keyring --adopt-from + explicit CLI.
# Closes the Phase 94D docstring contract ("explicit CLI (--init /
# --adopt-from)") that was never implemented. ADDITIVE to
# omnia_dev_engine/trust_core_v1/key_rotation.py: new constant
# DEFAULT_KEYRING_DIR (~/.omnia/keyring, never auto-created by imports),
# new adopt_from() (fail-closed: KEY_FILE_MISSING / KEY_BAD_MODE /
# KEY_BAD_LENGTH / PRIMARY_ALREADY_EXISTS; SOURCE never modified or
# deleted; atomic primary.key 0600 copy; creates retired/), new _cli()
# (--dir / --init / --adopt-from; prints ONLY public key_ids, never key
# material), and the __main__ entrypoint. Existing behavior (KeyRing,
# load_keyring, init_keyring, rotate_key) is UNCHANGED.
# Plus NEW test file tests/test_keyring_adopt.py (7 tests).
# TWO gated artifacts, both fail-closed and idempotent; partial-state
# guard like 042/044/047; both .new files written AND gated before any mv.
# Constants embedded (94N-fix).
M="omnia_dev_engine/trust_core_v1/key_rotation.py"
T="tests/test_keyring_adopt.py"
M_OLD="fe76b7dcb7dc799fa7c7151e544e9c83b9eaa32d5f1e92e2a7839dd2f11f0134"
M_NEW="f00e0de767d3d64aa61b03d3b9aaf2470072951f358101d6631ec3f25180e4f4"
T_SHA="96d697e9e30341a0495859ef10892494286bef1e239aa62691ee59c9c6ac6946"
if [ -f "$M" ] && [ -f "$T" ] && echo "$M_NEW  $M" | sha256sum -c - >/dev/null 2>&1; then echo "049_ALREADY_PRESENT"; exit 0; fi
M_IS_NEW=0
if [ -f "$M" ] && echo "$M_NEW  $M" | sha256sum -c - >/dev/null 2>&1; then M_IS_NEW=1; fi
if [ "$M_IS_NEW" = "1" ] || [ -f "$T" ]; then echo "049_PARTIAL_STATE_FAIL_STOP"; exit 1; fi
if [ ! -f "$M" ]; then echo "049_MODULE_MISSING_FAIL_STOP"; exit 1; fi
echo "$M_OLD  $M" | sha256sum -c - >/dev/null 2>&1 || { echo "049_MOD_PRE_GATE_FAIL_STOP"; exit 1; }
cat > "$M.new" <<'P49MOD'
"""Phase 94D: rotation-aware signing keyring (fail-closed, no auto-create).

Policy (power = explicit action + auditable state):
- Keys live as raw-byte files, mode 0600, never printed or logged.
- primary.key   : current signing key.
- retired/*.key : previous keys, UTC-stamped names, kept ONLY so that
                  receipts signed in the past stay verifiable (overlap
                  window). They can never sign again through this module.
- This module NEVER auto-creates keys; creation happens only via the
  explicit CLI (--init / --adopt-from).
- Rotation refuses key reuse and bad lengths; disk writes are atomic
  (tmp file + os.replace) with explicit 0600 enforcement.
"""
from __future__ import annotations

import hashlib
import os
import stat
from datetime import datetime, timezone

from .receipt_signing import ReceiptSigner

MIN_KEY_LEN = 16
_STAMP_FMT = "%Y%m%dT%H%M%S%fZ"
_KEY_ID_LEN = 16

# Default keyring location (explicit, loud; created only by --init or
# --adopt-from, never auto-created by imports).
DEFAULT_KEYRING_DIR = os.path.expanduser("~/.omnia/keyring")


class KeyRotationError(Exception):
    """Raised for every fail-closed keyring violation."""


def key_id(key: bytes) -> str:
    """Safe public identifier for a key (sha256 prefix; NOT the key)."""
    return hashlib.sha256(key).hexdigest()[:_KEY_ID_LEN]


def _validate_key(key: bytes) -> bytes:
    if not isinstance(key, bytes) or len(key) < MIN_KEY_LEN:
        raise KeyRotationError("KEY_BAD_LENGTH")
    return key


def _check_mode(path: str) -> None:
    mode = stat.S_IMODE(os.stat(path).st_mode)
    if mode != 0o600:
        raise KeyRotationError("KEY_BAD_MODE")


def _read_key(path: str) -> bytes:
    if not os.path.isfile(path):
        raise KeyRotationError("KEY_FILE_MISSING")
    _check_mode(path)
    with open(path, "rb") as fh:
        return fh.read().strip()


def _write_key_atomic(path: str, key: bytes) -> None:
    tmp = path + ".tmp"
    if os.path.exists(tmp):
        os.remove(tmp)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(fd, key)
    finally:
        os.close(fd)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


class KeyRing:
    """Primary signer plus an ordered list of retired signers."""

    def __init__(self, primary: ReceiptSigner, retired=()) -> None:
        self._primary = primary
        self._retired = list(retired)

    @property
    def alg(self) -> str:
        return self._primary.alg

    def sign(self, message: str) -> tuple[str, str]:
        return self._primary.sign(message)

    def verify(self, message: str, alg: str, signature_hex: str) -> dict:
        """Verify against primary, then retired (oldest last)."""
        if self._primary.verify(message, alg, signature_hex):
            return {"valid": True, "key_slot": "primary", "alg": alg}
        for i, signer in enumerate(self._retired):
            if signer.verify(message, alg, signature_hex):
                return {"valid": True, "key_slot": "retired:%d" % i,
                        "alg": alg}
        return {"valid": False, "key_slot": "", "alg": alg}


def load_keyring(base_dir: str) -> KeyRing:
    primary_path = os.path.join(base_dir, "primary.key")
    primary = ReceiptSigner(_read_key(primary_path))
    retired = []
    retired_dir = os.path.join(base_dir, "retired")
    if os.path.isdir(retired_dir):
        for name in sorted(os.listdir(retired_dir)):
            if not name.endswith(".key"):
                continue
            retired.append(ReceiptSigner(
                _read_key(os.path.join(retired_dir, name))))
    return KeyRing(primary, retired)


def init_keyring(base_dir: str, key: bytes | None = None) -> str:
    primary_path = os.path.join(base_dir, "primary.key")
    if os.path.exists(primary_path):
        raise KeyRotationError("PRIMARY_ALREADY_EXISTS")
    key = _validate_key(key if key is not None else os.urandom(32))
    os.makedirs(base_dir, exist_ok=True)
    os.makedirs(os.path.join(base_dir, "retired"), exist_ok=True)
    _write_key_atomic(primary_path, key)
    return key_id(key)


def rotate_key(base_dir: str, new_key: bytes | None = None) -> dict:
    """Archive current primary under retired/ and install the new key."""
    primary_path = os.path.join(base_dir, "primary.key")
    old_key = _read_key(primary_path)
    new_key = _validate_key(new_key if new_key is not None else os.urandom(32))
    retired_dir = os.path.join(base_dir, "retired")
    os.makedirs(retired_dir, exist_ok=True)
    for name in sorted(os.listdir(retired_dir)):
        if name.endswith(".key") and _read_key(
                os.path.join(retired_dir, name)) == new_key:
            raise KeyRotationError("KEY_REUSE")
    if new_key == old_key:
        raise KeyRotationError("KEY_REUSE")
    # unique retired filename even for two rotations in the same second
    n = 0
    while True:
        stamp = datetime.now(timezone.utc).strftime(_STAMP_FMT)
        if n:
            stamp += "-%d" % n
        retired_path = os.path.join(retired_dir, stamp + ".key")
        if not os.path.exists(retired_path):
            break
        n += 1
    _write_key_atomic(retired_path, old_key)
    _write_key_atomic(primary_path, new_key)
    return {"old_key_id": key_id(old_key), "new_key_id": key_id(new_key),
            "retired_as": stamp + ".key"}


def adopt_from(base_dir: str, source_path: str) -> str:
    """Adopt an EXISTING 0600 key file as the keyring primary (queue step 049).

    Closes the docstring contract promised since Phase 94D ("explicit CLI
    (--init / --adopt-from)") that was never implemented. Fail-closed:
    a missing source (KEY_FILE_MISSING), a source with wrong permissions
    (KEY_BAD_MODE), a too-short key (KEY_BAD_LENGTH), or an existing
    primary (PRIMARY_ALREADY_EXISTS) all refuse. The SOURCE file is never
    modified or deleted; the key is copied atomically as primary.key 0600.
    """
    key = _validate_key(_read_key(source_path))
    primary_path = os.path.join(base_dir, "primary.key")
    if os.path.exists(primary_path):
        raise KeyRotationError("PRIMARY_ALREADY_EXISTS")
    os.makedirs(base_dir, exist_ok=True)
    os.makedirs(os.path.join(base_dir, "retired"), exist_ok=True)
    _write_key_atomic(primary_path, key)
    return key_id(key)


def _cli(argv: list[str]) -> int:
    """Explicit keyring CLI (docstring contract, queue step 049).

    Never prints key material - only public key_ids and paths.
    """
    base = DEFAULT_KEYRING_DIR
    args = list(argv)
    if "--dir" in args:
        i = args.index("--dir")
        if i + 1 >= len(args):
            print("usage: --dir DIR")
            return 2
        base = args[i + 1]
        del args[i:i + 2]
    if not args:
        print("usage: key_rotation --init | --adopt-from SOURCE [--dir DIR]")
        return 2
    if args[0] == "--init":
        print("KEYRING_INIT_OK:%s" % init_keyring(base))
        return 0
    if args[0] == "--adopt-from":
        if len(args) < 2:
            print("usage: --adopt-from SOURCE")
            return 2
        print("KEYRING_ADOPT_OK:%s" % adopt_from(base, args[1]))
        return 0
    print("UNKNOWN_ARG:%s" % args[0])
    return 2


if __name__ == "__main__":  # pragma: no cover
    import sys
    raise SystemExit(_cli(sys.argv[1:]))
P49MOD
echo "$M_NEW  $M.new" | sha256sum -c - >/dev/null 2>&1 || { echo "049_MOD_CHECKSUM_FAIL_NO_MV"; rm -f "$M.new"; exit 1; }
cat > "$T.new" <<'P49TST'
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
P49TST
echo "$T_SHA  $T.new" | sha256sum -c - >/dev/null 2>&1 || { echo "049_TEST_CHECKSUM_FAIL_NO_MV"; rm -f "$M.new"; rm -f "$T.new"; exit 1; }
mv "$M.new" "$M"
mv "$T.new" "$T"
echo "049_MODULE_OK"
echo "049_TESTS_OK"
echo "049_APPLIED"
