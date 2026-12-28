#!/usr/bin/env bash
# 041 (self-contained): Phase 101 design doc - Proof-Carrying Receipts.
# Document-only step (maintainer gate "OK 101" given 2026-12-28 AFTER both
# hold-gates resolved: GAP #1 closed by 040, R1 closed by 038). Ships
# docs/OMNIA_PROOF_CARRYING_RECEIPTS_DESIGN_20261228.md: per-claim
# epistemic_status (OBSERVED/INFERRED/UNKNOWN) for evidence receipts,
# fail-closed rules (OBSERVED needs evidence_id; INFERRED needs
# derivation; missing = UNKNOWN for backward compatibility; no post-build
# upgrades), what v1 does NOT do, 4-part acceptance criteria, and the
# claims-vs-execution distinction (epistemic_status grades claims; the
# trust chain grades execution). NO code, NO schema change, NO test
# change in this step. New file, checksum-gated, fail-closed, idempotent.
# Constants embedded (94N-fix).
F="docs/OMNIA_PROOF_CARRYING_RECEIPTS_DESIGN_20261228.md"
D_SHA="ece97c674d002fbffe2fb5b6aa0cd2a0baa515a6efea9dee0490303bd7c6b707"
if [ -f "$F" ]; then echo "041_ALREADY_PRESENT"; exit 0; fi
mkdir -p docs
cat > "$F.new" <<'P41INNER'
# OMNIA Phase 101 - Proof-Carrying Receipts: design (2026-12-28)

STATUS: GOVERNED design document (queue step 041), maintainer gate "OK 101"
given 2026-12-28 AFTER both hold-gates resolved (GAP #1 closed by step 040;
R1 closed by step 038 - see docs/OMNIA_GAP1_AND_PHASE100_GATES_DECISION_20261228.md
Decision 2). Document-only step: NO code, NO schema change, NO test change
in this step. The implementation ladder (design -> impl -> tests -> demo ->
HUMAN GATE -> adopt -> receipt) applies to the code steps that follow.

## 1. The problem

The vision corpus records the principle (docs/OMNIA_SEVEN_DOMAINS_35_SUPERSYSTEMS_20261228.md
lines 52-55): OMNIA must be able to state "what was OBSERVED; what is
EVIDENCE-SUPPORTED; what is still UNKNOWN". The current evidence receipt
schema (omnia_dev_engine/trust_core_v1/receipt_generator.py,
EvidenceReceiptGenerator.build_receipt, ~lines 21-107) carries a receipt-
level validation_status / final_state and links claim/source/evidence IDs -
but the individual CLAIMS inside a receipt carry NO per-claim epistemic
level. A claim that was directly observed and a claim that was merely
inferred look identical on the receipt. The receipt proves THAT a run
happened; it does not carry, per claim, HOW WELL KNOWN the claim is. That
gap is exactly what the fail-closed gate incident of 2026-12-28
(033_CHECKSUM_FAIL_NO_MV, recorded in ROADMAP section 18 and
docs/OMNIA_PROCESS_LESSONS_20261228.md Lesson 010 standing lesson) showed
to matter: gates are the product, and gates need graded evidence.

## 2. The design in one paragraph

Extend the evidence receipt BODY with a per-claim epistemic field:
every claim in the "claims" list may carry "epistemic_status" with
exactly one of three fail-closed values - OBSERVED (backed by at least
one linked evidence_id in the same receipt), INFERRED (must carry a
non-empty "derivation" note naming its inputs), or UNKNOWN (default for
any claim lacking the field, for full backward compatibility). The
receipt content_hash already covers the whole body via canonical_digest,
so signed/receipted digests automatically protect the new field with no
signature-format change; independently_verified invariant (never True
without validation_status VERIFIED) is unchanged; the Trust Core trust
chain UNKNOWN -> OBSERVED -> SUPPORTED -> VERIFIED -> AUTHORIZED ->
EXECUTED -> RECORDED -> AUDITED (matrix legend, lines 22-23) stays the
authoritative state model - epistemic_status grades CLAIMS, trust
states grade EXECUTION, and the two must not be conflated.

## 3. Fail-closed rules v1

1. epistemic_status accepts ONLY the three literals (case-sensitive);
   anything else fails receipt construction (no silent coercion).
2. OBSERVED requires >= 1 evidence_id linked in the same receipt;
   otherwise construction fails (PROOF_CARRYING_OBSERVED_NEEDS_EVIDENCE).
3. INFERRED requires a non-empty "derivation" string;
   otherwise construction fails (PROOF_CARRYING_INFERRED_NEEDS_DERIVATION).
4. A missing epistemic_status means UNKNOWN - old receipts (and old
   callers) verify unchanged; no migration, no rewrite of history.
5. verify paths that recompute digests (receipt audit.content_hash,
   model_receipt.content_hash) are untouched; any tamper with an
   epistemic field breaks the digest exactly like any other field.
6. No epistemic status may ever be UPGRADED after the receipt is built;
   correction = new receipt referencing the old receipt_id.

## 4. What v1 deliberately does NOT do

- No automatic inference of epistemic status from sources; the producer
  states it and the schema constrains it (auto-grading is gated future
  work and would itself need evidence).
- No change to IntentLedger schema, receipts of governance_audit, or the
  signing policy (0600, loud key creation) - untouched.
- No claim that all existing receipts become proof-carrying; they remain
  valid legacy receipts whose claims read as UNKNOWN.
- No engine wiring: receipt producers opt in per call.

## 5. Acceptance criteria (4 parts)

1. Structural: a receipt with OBSERVED-without-evidence or
   INFERRED-without-derivation fails closed with the named error codes;
   the three literals are the only accepted values.
2. Behavioral: a full happy-path receipt with mixed statuses
   (OBSERVED + INFERRED + UNKNOWN claims) builds, digests, and verifies;
   old-shape receipts (no epistemic field) build and verify identically
   to today (byte-comparable body minus nothing - field absent).
3. Integrity: flipping any epistemic value after build breaks the
   content_hash check (fail-closed tamper evidence, no signature change).
4. Process: new tests in a NEW test file (additive), full suite green on
   device, governance_audit AUDIT_OK, receipt written to the 0600 receipt
   directory, queue step applied via apply_next with checksum gate.

## 6. Mapping to the architecture

- L7 OMNIA Trust Core (supersystems 26 Trust Core + 27 Evidence + 28
  Provenance): the epistemic field lives in the receipt body - owned by
  the same module family as receipts today.
- Phase 6 Claim Engine / Phase 8 Evidence Evaluator: future consumers of
  per-claim epistemic levels; this design changes nothing in them.
- R1 index + R2: the public verification procedure is unaffected; if
  implementation lands, the R1 capabilities table gains a row ONLY with
  on-device evidence (same rule as today).

Honesty: this document authorizes nothing to run; it defines a contract.
The next gated step (implementation) must land the rules of section 3
exactly, or fail its review.
P41INNER
echo "$D_SHA  $F.new" | sha256sum -c - >/dev/null 2>&1 || { echo "041_CHECKSUM_FAIL_NO_MV"; rm -f "$F.new"; exit 1; }
mv "$F.new" "$F"
echo "041_DESIGN_OK"
echo "041_APPLIED"
