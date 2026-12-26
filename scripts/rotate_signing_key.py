#!/usr/bin/env python3
"""Phase 94D CLI: signing-key lifecycle. Never prints key material.

usage:
  rotate_signing_key.py --status
  rotate_signing_key.py --init [--adopt-from PATH]
  rotate_signing_key.py --rotate [--new-key-file PATH]

Keyring dir: $OMNIA_KEYRING_DIR or ~/.omnia/signing_keys
"""
from __future__ import annotations
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(
    os.path.abspath(__file__)), ".."))
from omnia_dev_engine.trust_core_v1.key_rotation import (
    KeyRotationError, init_keyring, key_id, load_keyring, rotate_key)


def _base_dir() -> str:
    return os.environ.get("OMNIA_KEYRING_DIR") or os.path.join(
        os.path.expanduser("~"), ".omnia", "signing_keys")


def _read_new_key(argv: list[str]) -> bytes | None:
    if "--new-key-file" not in argv:
        return None
    path = argv[argv.index("--new-key-file") + 1]
    if not os.path.isfile(path):
        raise KeyRotationError("NEW_KEY_FILE_MISSING")
    mode = os.stat(path).st_mode & 0o777
    if mode != 0o600:
        raise KeyRotationError("NEW_KEY_BAD_MODE")
    with open(path, "rb") as fh:
        return fh.read().strip()


def main() -> int:
    argv = sys.argv[1:]
    base = _base_dir()
    try:
        if "--status" in argv:
            ring = load_keyring(base)
            print("KEYRING_DIR:", base)
            print("PRIMARY_ALG:", ring.alg)
            print("RETIRED_COUNT:", len(ring._retired))
            return 0
        if "--init" in argv:
            key = None
            if "--adopt-from" in argv:
                src = argv[argv.index("--adopt-from") + 1]
                mode = os.stat(src).st_mode & 0o777
                if mode != 0o600:
                    raise KeyRotationError("ADOPT_SOURCE_BAD_MODE")
                with open(src, "rb") as fh:
                    key = fh.read().strip()
            kid = init_keyring(base, key)
            print("KEY_INIT_OK")
            print("KEY_ID:", kid)
            return 0
        if "--rotate" in argv:
            rec = rotate_key(base, _read_new_key(argv))
            print("KEY_ROTATE_OK")
            print("OLD_KEY_ID:", rec["old_key_id"])
            print("NEW_KEY_ID:", rec["new_key_id"])
            print("RETIRED_AS: retired/" + rec["retired_as"])
            return 0
        print("usage: rotate_signing_key.py --status|--init|--rotate "
              "[--adopt-from PATH] [--new-key-file PATH]", file=sys.stderr)
        return 2
    except KeyRotationError as exc:
        print("KEY_ROTATION_FAILED:", exc.args[0])
        return 1


if __name__ == "__main__":
    sys.exit(main())
