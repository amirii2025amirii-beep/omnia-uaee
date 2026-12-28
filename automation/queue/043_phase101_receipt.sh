#!/usr/bin/env bash
# 043 (self-contained): Phase 101 receipt - ROADMAP section 20.
# Document-only, additive step: appends the on-device receipt of the
# Phase 101 implementation (step 042) to docs/UAEE_ROADMAP_20261226.md.
# NO code, NO test, NO module change in this step. Checksum-gated
# (roadmap old->new), fail-closed, idempotent. Constants embedded (94N-fix).
R="docs/UAEE_ROADMAP_20261226.md"
R_OLD="23ea3daac8b9025e966e761f60a630c6391cdd0c36aa267aa9e6f56368c9ecc7"
R_NEW="c45c05d5115ebb4ed465e3c723cad63180ffed036c9fc49b0045c961e53dcfa8"
if grep -q "^## 20\. " "$R"; then echo "043_ALREADY_PRESENT"; exit 0; fi
if [ ! -f "$R" ]; then echo "043_ROADMAP_MISSING_FAIL_STOP"; exit 1; fi
echo "$R_OLD  $R" | sha256sum -c - >/dev/null 2>&1 || { echo "043_ROAD_PRE_GATE_FAIL_STOP"; exit 1; }
cp "$R" "$R.new" || { echo "043_CP_FAIL"; exit 1; }
cat >> "$R.new" <<'R43INNER'
## 20. Receipt: Phase 101 implementation - Proof-Carrying Receipts

Queue step 042 implemented the Phase 101 design
(docs/OMNIA_PROOF_CARRYING_RECEIPTS_DESIGN_20261228.md, section 3) EXACTLY:
per-claim epistemic_status on evidence-receipt claims with only the three
case-sensitive literals OBSERVED / INFERRED / UNKNOWN; OBSERVED requires a
linked evidence_id in the SAME receipt (PROOF_CARRYING_OBSERVED_NEEDS_EVIDENCE);
INFERRED requires a non-empty derivation note
(PROOF_CARRYING_INFERRED_NEEDS_DERIVATION); any other value fails construction
(PROOF_CARRYING_BAD_STATUS); a missing field means UNKNOWN for full backward
compatibility. First modification of an existing module since step 034:
omnia_dev_engine/trust_core_v1/receipt_generator.py is additive only
(EPISTEMIC_STATUSES + ProofCarryingReceiptError(ValueError) +
_validate_claim_epistemics + ONE call in build_receipt); digest and signature
behavior unchanged - the receipt content_hash already covers the whole body,
so the new field is tamper-evident with NO signature format change. Plus NEW
test file tests/test_proof_carrying_receipts.py (9 tests, additive).
Device evidence (2026-12-28, commit c31958d): transfer-sha gate
98e82050b5cf88c742e667529906322024e82dbd995a1751e910421e8418b3f2 OK;
042_APPLIED via apply_next; module sha b1c6afe67784d1851c77f10e46fbd7b7b9e1474307b4b57815c651cefdec00a5
-> e21521e10ce054257c763d878ba785a33a31460ca001f15065feb78d8b54b293; test sha
e3b980ea71300d23abf1ca77d1e3d8dfcd98378833aa230140c0401f6af37441; full suite
916 passed + 13 subtests (run twice, once with -rf; no flaky failure);
governance audit AUDIT_OK; backup omnia-backup-20261228-213431.bundle (14 refs);
tag omnia-v0.6-proof-carrying. Sandbox verify cycle before transfer: clean
apply, rerun 042_ALREADY_PRESENT, two separate tamper gates (module post-gate
and test post-gate) each FAIL_NO_MV with rc=1 and no .new files left, and a
byte-identical regeneration of the queue script. Honesty: no engine producer
populates epistemic_status yet - receipt producers opt in per call (design
section 4); legacy receipts verify unchanged and their claims read as UNKNOWN.
The R1 capabilities table gains a row only with further on-device evidence
(same rule as today). R2 stays open.
R43INNER
echo "$R_NEW  $R.new" | sha256sum -c - >/dev/null 2>&1 || { echo "043_ROAD_POST_GATE_FAIL_NO_MV"; rm -f "$R.new"; exit 1; }
mv "$R.new" "$R"
echo "043_ROAD_OK"
echo "043_APPLIED"
