#!/usr/bin/env python3
"""Phase 89: approve an OMNIA challenge from a second terminal session.

Reads the DEDICATED approval key (~/.omnia/approval_key, mode 600 — never
the receipt signing key), signs the given challenge and prints
"<alg>:<proof_hex>"; paste that single line back into the live demo.

Usage:
  python3 scripts/approval_sign.py <challenge-hex>
"""
from __future__ import annotations

import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner

APPROVAL_KEY_PATH = os.path.join(os.path.expanduser("~"), ".omnia",
                                 "approval_key")


def main() -> int:
    if len(sys.argv) != 2 or not sys.argv[1].strip():
        print("usage: approval_sign.py <challenge-hex>", file=sys.stderr)
        return 2
    challenge = sys.argv[1].strip()
    if not os.path.exists(APPROVAL_KEY_PATH):
        print("APPROVAL_KEY_MISSING — run the live demo once to create it",
              file=sys.stderr)
        return 2
    with open(APPROVAL_KEY_PATH, "rb") as f:
        key = f.read().strip()
    alg, proof = ReceiptSigner(key).sign(challenge)
    print(f"{alg}:{proof}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
