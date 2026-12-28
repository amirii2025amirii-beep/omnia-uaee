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
