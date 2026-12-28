#!/usr/bin/env bash
# 045 (self-contained): Phase 101 receipt - ROADMAP section 21.
# Document-only, additive step: appends the on-device receipt of the first
# REAL epistemic producer (step 044) to docs/UAEE_ROADMAP_20261226.md.
# NO code, NO test, NO module change in this step. Checksum-gated
# (roadmap old->new), fail-closed, idempotent. Constants embedded (94N-fix).
R="docs/UAEE_ROADMAP_20261226.md"
R_OLD="c45c05d5115ebb4ed465e3c723cad63180ffed036c9fc49b0045c961e53dcfa8"
R_NEW="373202936d8357ddb2edd3604718ca0139ffcbc7546bc30745a94be35e4f78f8"
if grep -q "^## 21\. " "$R"; then echo "045_ALREADY_PRESENT"; exit 0; fi
if [ ! -f "$R" ]; then echo "045_ROADMAP_MISSING_FAIL_STOP"; exit 1; fi
echo "$R_OLD  $R" | sha256sum -c - >/dev/null 2>&1 || { echo "045_ROAD_PRE_GATE_FAIL_STOP"; exit 1; }
cp "$R" "$R.new" || { echo "045_CP_FAIL"; exit 1; }
cat >> "$R.new" <<'R45INNER'
## 21. Receipt: Phase 101 first real epistemic producer (step 044)

Queue step 044 wired the Phase 101 contract into the one real receipt
producer: omnia_dev_engine/trust_core_v1/integration_coordinator.py
(record_end_to_end_step). Conservative fail-closed mapping, additive only:
a claim on the receipt is graded epistemic_status OBSERVED ONLY if its
trust-chain status is positively evaluated (OBSERVED / SUPPORTED / VERIFIED)
AND the evidence recorded in THIS receipt is linked to the claim; every other
status (including CONTRADICTED and UNLINKED evidence) stays UNKNOWN as an
explicit field. No automatic upgrade path; correction = new receipt. Digest
and signature behavior unchanged. Plus NEW test file
tests/test_phase101_first_producer.py (4 tests).
Device evidence (2026-12-28, commit 227769d): transfer-sha gate
f7f4ffcb7bd7303b014247a3835b817185364e5f3115d7af99f253e4f362e65d OK;
044_APPLIED via apply_next; module sha
484c5203a15201ffe4a19118b1053fc093d410d5808dc427ee4555f58ca79001
-> 7e651aecd4ef5149d8ab544954d0c22548c6e1fba6e29ff21bff8e82171a3fa8; test sha
de106dac42d77db082fb42ab1c4126e91f7e51dccc073da611a03588ce07fb78; full suite
920 passed + 13 subtests; governance audit AUDIT_OK; backup
omnia-backup-20261228-221036.bundle (16 refs); tag omnia-v0.6-first-producer.
Sandbox verify cycle before transfer: clean apply, rerun 044_ALREADY_PRESENT,
two separate tamper gates (module post-gate and test post-gate) each
FAIL_NO_MV with rc=1 and no .new files left, byte-identical regeneration.
Honesty: receipts built by record_end_to_end_step now ALWAYS carry an explicit
epistemic_status per claim; this is the first real use of the Phase 101
contract (steps 041-043 were design, schema rules, and receipt of the impl).
The R1 capabilities table may now add a row ONLY in the public Gist with these
on-device shas cited; R2 stays open.
R45INNER
echo "$R_NEW  $R.new" | sha256sum -c - >/dev/null 2>&1 || { echo "045_ROAD_POST_GATE_FAIL_NO_MV"; rm -f "$R.new"; exit 1; }
mv "$R.new" "$R"
echo "045_ROAD_OK"
echo "045_APPLIED"
