#!/usr/bin/env bash
# 024 (self-contained): ROADMAP receipt for the signing-key policy
# (debt payoff). Append-only section 17, checksum-gated old->new,
# fail-closed, idempotent. Constants embedded (94N-fix).
F="docs/UAEE_ROADMAP_20261226.md"
OLD="3a14af6e99f2eeb5069930b9687ea9f0c0b6b12e42fa0d216bdf8b9c63940e33"
NEW="06e11e13f5d22cdb042a53b015a084a08db1e462de645dc80565e719bcff4237"
if grep -q "^## 17\. " "$F"; then echo "024_ALREADY_PRESENT"; exit 0; fi
if [ ! -f "$F" ]; then echo "024_ROADMAP_MISSING_FAIL_STOP"; exit 1; fi
echo "$OLD  $F" | sha256sum -c - >/dev/null 2>&1 || { echo "024_ROAD_PRE_GATE_FAIL_STOP"; exit 1; }
cp "$F" "$F.new" || { echo "024_CP_FAIL"; exit 1; }
cat >> "$F.new" <<'R24INNER'


## 17. Receipt: signing-key policy (debt payoff - loud key creation)

Phase 99 debt recorded earlier is PAID: omnia_dev_engine/trust_core_v1/
receipt_signing.py (ea4fc5b2 -> dcb781b6) now enforces the policy from
docs/OMNIA_SIGNING_KEY_POLICY_20261228.md (d567da9d, queue step 022):
auto-created signing keys get a 0600 receipt
(signing_key_receipt_*.json) recording the event, timestamp, key path
and the PUBLIC key_id only - never the key material; an existing key
file must be mode 0600 or the loader FAILS CLOSED with
SigningKeyPolicyError("KEY_FILE_BAD_MODE:<path>:<mode>") plus an
actionable remediation hint. ReceiptSigner gains a read-only key_id
property (same key_id function as key_rotation; one-way import).
Behavioral tests: tests/test_signing_key_policy.py (fcb5436c, 5 tests);
sandbox 20/20 green (signing + receipt_signing + key_rotation),
on-device 20/20 (2026-12-28) and FULL SUITE under the BCP gate:
899 passed + 13 subtests, then PUSHED_CLEAN. Honesty: the default key
path and the OMNIA_SIGNING_KEY env override are UNCHANGED (BCP), the
94D/94E contracts are untouched, and a recorded creation does not make
an untracked key trustworthy across environments - cross-environment
trust still requires the explicit keyring (--init / --adopt-from /
--rotate); R2 stays open.
R24INNER
echo "$NEW  $F.new" | sha256sum -c - >/dev/null 2>&1 || { echo "024_ROAD_POST_GATE_FAIL_NO_MV"; rm -f "$F.new"; exit 1; }
mv "$F.new" "$F"
echo "024_ROAD_OK"
echo "024_APPLIED"
