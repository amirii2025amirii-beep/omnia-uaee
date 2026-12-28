#!/usr/bin/env bash
# 048 (self-contained): receipt of the L15 Install smoke test - ROADMAP
# section 22. Document-only, additive step: appends the on-device receipt
# of the default-mode `python setup_omnia.py` run (SETUP96_DONE, receipt
# sha256 d00fb559...) to docs/UAEE_ROADMAP_20261226.md. Closes the install
# smoke test gate from UNKNOWN to OBSERVED. NO code, NO test, NO module
# change in this step. Checksum-gated (roadmap old->new), fail-closed,
# idempotent. Constants embedded (94N-fix).
R="docs/UAEE_ROADMAP_20261226.md"
R_OLD="373202936d8357ddb2edd3604718ca0139ffcbc7546bc30745a94be35e4f78f8"
R_NEW="cd44cf89c65e78242faf5d5b150a567d361c90e41a3a660c4f6a0cf2af9efc70"
if grep -q "^## 22\. " "$R"; then echo "048_ALREADY_PRESENT"; exit 0; fi
if [ ! -f "$R" ]; then echo "048_ROADMAP_MISSING_FAIL_STOP"; exit 1; fi
echo "$R_OLD  $R" | sha256sum -c - >/dev/null 2>&1 || { echo "048_ROAD_PRE_GATE_FAIL_STOP"; exit 1; }
cp "$R" "$R.new" || { echo "048_CP_FAIL"; exit 1; }
cat >> "$R.new" <<'R48INNER'
## 22. Receipt: L15 Install smoke test - default-mode setup run ON-DEVICE

The L15 install smoke test, gated as UNKNOWN since queue step 040, was
executed by the maintainer ON-DEVICE (2026-12-28, ~22:22 local, repo at
commit de6eb52): `python setup_omnia.py` in DEFAULT mode (engine
self-verification, no UAEE data required). Result: SETUP96_DONE. Evidence:
- setup's own scoped suite: PYTEST 830 passed + 13 subtests (fail-closed);
- synthetic end-to-end demo: {"allow": "ALLOW", "deny_no_policy": "DENY",
  "deny_unknown": "DENY", "federation": {"appended": 1, "conflicts": [],
  "entries": 3}, "hash_match": true, "manifest_a_entries": 2,
  "supported_status": "SUPPORTED", "unknown_status": "UNKNOWN"};
- setup receipt: ~/omnia_setup_receipt_20261228T222222.json, sha256
  d00fb559988b43b6a229097d43bcd64d80ceb365b2e95da1e0c67665e997d445.
Honesty (per docs/OMNIA_L15_OWNERSHIP_DECISION_20261228.md section 3): this
closes the INSTALL SMOKE TEST gate from UNKNOWN to OBSERVED - the one-command
setup ran successfully on the real device and its receipt digest is recorded.
It does NOT claim a fresh-device installation test, and the run itself made
no repository change (the receipt lives outside the repo). The full device
suite at the following queue step (047) was 924 passed + 13 subtests,
AUDIT_OK. With this receipt, L15 (owner: supersystem 23 Universal Execution
Fabric) holds: Run/Operate textually supported; Install = explicit maintainer
assignment WITH a passing on-device smoke test (OBSERVED). R2 stays open.
R48INNER
echo "$R_NEW  $R.new" | sha256sum -c - >/dev/null 2>&1 || { echo "048_ROAD_POST_GATE_FAIL_NO_MV"; rm -f "$R.new"; exit 1; }
mv "$R.new" "$R"
echo "048_ROAD_OK"
echo "048_APPLIED"
