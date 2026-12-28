#!/usr/bin/env bash
# 022 (self-contained): signing-key policy design doc - pays the
# recorded _load_or_create_key() debt (loud key creation, fail-closed
# mode check, key_id receipts). Checksum-guarded, fail-closed,
# idempotent. Constants embedded (94N-fix).
F="docs/OMNIA_SIGNING_KEY_POLICY_20261228.md"
D_SHA="d567da9dfd0326001ada38a1ad06d35a7486006ae493f2256735317a2a237a81"
if [ -f "$F" ]; then echo "022_ALREADY_PRESENT"; exit 0; fi
mkdir -p docs
cat > "$F.new" <<'S22INNER'
# OMNIA Signing-Key Policy - design (Phase 99, debt payoff, 2026-12-28)

Pays the recorded ROADMAP debt: the `_load_or_create_key()` policy.
Problem today: a missing key is silently auto-created and never
recorded, and an existing key file is used regardless of its
permissions - silent key material and silent weak permissions are
both honesty violations.

## 1. Policy decision (power = explicit action + auditable state)

- Default path (~/.omnia/receipt_signing.key) and the
  OMNIA_SIGNING_KEY env override are UNCHANGED (BCP: no behavioral
  break for existing scripts, incl.
  scripts/self_evolution_live_demo_openrouter.py).
- ENV key: returned as-is (operator-controlled, no side effects).
- Existing key file: mode MUST be 0600, else FAIL-CLOSED with
  SigningKeyPolicyError("KEY_FILE_BAD_MODE:<path>:<mode>") and an
  actionable remediation hint. No silent use of weak permissions.
- Auto-created key: same behavior as before, PLUS a 0600 receipt
  (signing_key_receipt_*.json, OMNIA_RECEIPT_DIR or
  ~/uaee_inventory) recording the event, the timestamp, the key path
  and the public key_id (sha256 prefix via key_rotation.key_id).
  NEVER the key material.
- ReceiptSigner gains a read-only key_id property (same key_id
  function) so receipts can reference which key signed them.

## 2. Fail-closed / compatibility rules

- SigningKeyPolicyError is a RuntimeError subclass: callers that
  treated load failures as fatal still work; no exception contract
  is weakened.
- The 94D dual key-schedule and 94E Ed25519-selection contracts are
  untouched.
- Import direction: receipt_signing -> key_rotation only (one-way;
  key_rotation does not import receipt_signing).
- BCP gate: full pytest before master, as always.

## 3. Honesty boundaries

- The receipt records THAT a key was created and its public id; it
  does not make an untracked key trustworthy across environments.
  Cross-environment trust still requires the explicit keyring
  (--init / --adopt-from / --rotate).
- The auditor-style checks here are policy enforcement, not a claim
  of cryptographic strength.
S22INNER
echo "$D_SHA  $F.new" | sha256sum -c - >/dev/null 2>&1 || { echo "022_CHECKSUM_FAIL_NO_MV"; rm -f "$F.new"; exit 1; }
mv "$F.new" "$F"
echo "022_APPLIED"
