#!/usr/bin/env bash
# 023 (self-contained): signing-key policy implementation - pays the
# recorded _load_or_create_key() debt in
# omnia_dev_engine/trust_core_v1/receipt_signing.py (fail-closed mode
# check SigningKeyPolicyError + 0600 signing_key_created receipt with
# public key_id, never the key) and adds tests/test_signing_key_policy.py.
# Default key path and OMNIA_SIGNING_KEY env are UNCHANGED (BCP);
# 94D dual key-schedule / 94E Ed25519 contracts untouched; import is
# one-way receipt_signing -> key_rotation. Checksum-gated old->new,
# fail-closed, idempotent. Constants embedded (94N-fix).
F="omnia_dev_engine/trust_core_v1/receipt_signing.py"
T="tests/test_signing_key_policy.py"
OLD="ea4fc5b23d24807c5743434d3b01c5fc0c278557cb261adeddb46eb7511164c2"
NEW="dcb781b66c0a728ada3223f15585cf5f009ed3123ce81b9cc2d1e4784687e0ba"
T_SHA="fcb5436c472cce3240d901900f35da2fce5e56a7bc359ed43dba1f1153e1747b"
if grep -q "SigningKeyPolicyError" "$F" 2>/dev/null && [ -f "$T" ]; then echo "023_ALREADY_PRESENT"; exit 0; fi
if [ ! -f "$F" ]; then echo "023_SIGNING_MISSING_FAIL_STOP"; exit 1; fi
if [ -f "$T" ]; then echo "023_TEST_FILE_EXISTS_UNEXPECTED_FAIL_STOP"; exit 1; fi
echo "$OLD  $F" | sha256sum -c - >/dev/null 2>&1 || { echo "023_PRE_GATE_FAIL_STOP"; exit 1; }
cat > "$F.new" <<'S23INNER_RS'
from __future__ import annotations

import hashlib
import hmac
import json
import os
import stat
import time
from pathlib import Path

try:
    from nacl.signing import SigningKey as _NaclSigningKey
    from nacl.exceptions import BadSignatureError as _BadSignatureError
    HAVE_ED25519 = True
except ImportError:
    HAVE_ED25519 = False

ALG_ED25519 = "ED25519"
ALG_HMAC = "HMAC_SHA256"
DEFAULT_KEY_PATH = Path.home() / ".omnia" / "receipt_signing.key"


class SigningKeyPolicyError(RuntimeError):
    """Fail-closed signing-key policy violation (reason in args[0])."""


def _key_receipt_dir() -> str:
    return os.environ.get("OMNIA_RECEIPT_DIR") or os.path.expanduser("~/uaee_inventory")


def _record_key_created(key: bytes) -> None:
    """0600 receipt: THAT a key was created + public key_id. NEVER the key."""
    from omnia_dev_engine.trust_core_v1.key_rotation import key_id
    d = _key_receipt_dir()
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "signing_key_receipt_%s.json" % time.strftime("%Y%m%d-%H%M%S"))
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"event": "signing_key_created", "key_id": key_id(key),
                   "key_path": str(DEFAULT_KEY_PATH),
                   "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}, f, indent=1, sort_keys=True)
    os.chmod(path, 0o600)


def _load_or_create_key() -> bytes:
    # 2026-12-28 policy (docs/OMNIA_SIGNING_KEY_POLICY_20261228.md):
    # loud creation + fail-closed permission check. Default path and
    # the OMNIA_SIGNING_KEY env override are unchanged (BCP).
    env = os.environ.get("OMNIA_SIGNING_KEY")
    if env:
        return env.encode("utf-8")
    DEFAULT_KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DEFAULT_KEY_PATH.exists():
        mode = stat.S_IMODE(DEFAULT_KEY_PATH.stat().st_mode)
        if mode != 0o600:
            raise SigningKeyPolicyError(
                "KEY_FILE_BAD_MODE:%s:%o (remediate: chmod 600 %s)"
                % (DEFAULT_KEY_PATH, mode, DEFAULT_KEY_PATH))
        return DEFAULT_KEY_PATH.read_bytes().strip()
    key = os.urandom(32)
    DEFAULT_KEY_PATH.write_bytes(key)
    DEFAULT_KEY_PATH.chmod(0o600)
    _record_key_created(key)
    return key


class ReceiptSigner:
    """Signs receipt hashes with Ed25519 when PyNaCl is available, else HMAC-SHA256."""

    def __init__(self, key: bytes | None = None) -> None:
        self._key = key if key is not None else _load_or_create_key()
        self.alg = ALG_ED25519 if (HAVE_ED25519 and len(self._key) == 32) else ALG_HMAC
        # 94D FIX: derive BOTH key schedules eagerly so verify() works for
        # every alg tag regardless of the primary alg (legacy HMAC receipts
        # must stay verifiable after an Ed25519 migration).
        self._hmac_key = hashlib.sha256(b"omnia-hmac-expand:" + self._key).digest()
        self._ed = None
        if HAVE_ED25519 and len(self._key) == 32:
            self._ed = _NaclSigningKey(self._key)

    @property
    def key_id(self) -> str:
        """Public key identifier (sha256 prefix; NOT the key)."""
        from omnia_dev_engine.trust_core_v1.key_rotation import key_id
        return key_id(self._key)

    def sign(self, message: str) -> tuple[str, str]:
        msg = message.encode("utf-8")
        if self.alg == ALG_ED25519:
            sig = self._ed.sign(msg).signature
        else:
            sig = hmac.new(self._hmac_key, msg, hashlib.sha256).digest()
        return self.alg, sig.hex()

    def verify(self, message: str, alg: str, signature_hex: str) -> bool:
        msg = message.encode("utf-8")
        try:
            sig = bytes.fromhex(signature_hex)
        except ValueError:
            return False
        if alg == ALG_ED25519:
            if not HAVE_ED25519 or self._ed is None:
                return False
            if len(sig) != 64:  # 94D FIX #2: wrong-length proof fails closed
                return False
            try:
                self._ed.verify_key.verify(msg, sig)
                return True
            except (_BadSignatureError, ValueError):
                return False
        if alg == ALG_HMAC:
            expected = hmac.new(self._hmac_key, msg, hashlib.sha256).digest()
            return hmac.compare_digest(expected, sig)
        return False
S23INNER_RS
echo "$NEW  $F.new" | sha256sum -c - >/dev/null 2>&1 || { echo "023_POST_GATE_FAIL_NO_MV"; rm -f "$F.new"; exit 1; }
mv "$F.new" "$F"
cat > "$T.new" <<'S23INNER_TS'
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
S23INNER_TS
echo "$T_SHA  $T.new" | sha256sum -c - >/dev/null 2>&1 || { echo "023_TST_POST_GATE_FAIL_NO_MV"; rm -f "$T.new"; git checkout -- "$F"; exit 1; }
mv "$T.new" "$T"
echo "023_MOD_OK"
echo "023_TST_OK"
echo "023_APPLIED"
