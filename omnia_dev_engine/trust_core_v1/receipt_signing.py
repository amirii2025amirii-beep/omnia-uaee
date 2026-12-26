from __future__ import annotations

import hashlib
import hmac
import os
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


def _load_or_create_key() -> bytes:
    env = os.environ.get("OMNIA_SIGNING_KEY")
    if env:
        return env.encode("utf-8")
    DEFAULT_KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DEFAULT_KEY_PATH.exists():
        return DEFAULT_KEY_PATH.read_bytes().strip()
    key = os.urandom(32)
    DEFAULT_KEY_PATH.write_bytes(key)
    DEFAULT_KEY_PATH.chmod(0o600)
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
