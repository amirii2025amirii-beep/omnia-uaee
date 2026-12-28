#!/usr/bin/env bash
# 050 (self-contained): receipt - ROADMAP section 23 (first real DELEGATE
# + first real --adopt-from, both ON-DEVICE). Document-only, additive
# step: appends the gated record of the two device actions to
# docs/UAEE_ROADMAP_20261226.md. NO code, NO test, NO module change in
# this step. Checksum-gated (roadmap old->new), fail-closed, idempotent.
# Constants embedded (94N-fix).
R="docs/UAEE_ROADMAP_20261226.md"
R_OLD="cd44cf89c65e78242faf5d5b150a567d361c90e41a3a660c4f6a0cf2af9efc70"
R_NEW="d3f0168a15e0c2840dea0ecaf28286887013c8cc05688fb407c415edb57b262a"
if grep -q "^## 23\\. " "$R"; then echo "050_ALREADY_PRESENT"; exit 0; fi
if [ ! -f "$R" ]; then echo "050_ROADMAP_MISSING_FAIL_STOP"; exit 1; fi
echo "$R_OLD  $R" | sha256sum -c - >/dev/null 2>&1 || { echo "050_ROAD_PRE_GATE_FAIL_STOP"; exit 1; }
cp "$R" "$R.new" || { echo "050_CP_FAIL"; exit 1; }
cat >> "$R.new" <<'R50INNER'
## 23. Receipt: first real DELEGATE + first real keyring adoption (ON-DEVICE)

Two explicit device actions by the maintainer (2026-12-28, ~23:30 local,
repo at commit 12c1c84) - both OBSERVED, both changing device-local state
until this receipt records them:

(1) First real DELEGATE in the Intent Ledger: intent-ce3b94b76c25 (the
step-039 demo intent, deliberately left APPROVED until real execution
started) transitioned APPROVED -> DELEGATED via led.delegate(...,
task_ref="omnia-queue-steps-042-048", delegated_by="human-amir",
note="first real DELEGATE: governs the shipped implementation work").
Evidence: BEFORE: APPROVED; AFTER: DELEGATED | approved_by: human-amir;
VERIFY: INTENT_LEDGER_OK; projection: status DELEGATED, author system,
statement_digest 795d5e2da30005a04e196c984c8336235596009525a6d576563616a70e678823
(the step-047 read-projection fix observed working on-device). The
delegation governs already-shipped, already-receipted work (queue steps
042-048, commits c31958d..e9bfe27): delegation recorded AFTER the work
it governs - honesty over narrative.

(2) First real --adopt-from: the explicit keyring CLI shipped in queue
step 049 was used ON-DEVICE: _cli(["--adopt-from",
~/.omnia/receipt_signing.key]). Evidence: SRC_MODE 0o600; RC 0; output
KEYRING_ADOPT_OK:d1da918d4dee94ec (public key_id only, no key material);
~/.omnia/keyring now holds primary.key + retired/; the SOURCE file is
still present with mode 0o600 (adopt_from never modifies or deletes the
source). The Phase 94D docstring contract is now closed end-to-end: the
promised CLI exists (step 049) AND has served its intended purpose on
the real device. No automatic migration of any other key material is
claimed; the signing policy (receipt_signing.py DEFAULT_KEY_PATH) is
unchanged.

Honesty: both actions changed only device-local state (~/.omnia/GOALS.json
and ~/.omnia/keyring/), not the repository; this receipt is the
repository's gated record of them, same pattern as sections 20-22. The
full device suite at the adopting step (049) was 931 passed + 13
subtests, AUDIT_OK. R2 stays open.
R50INNER
echo "$R_NEW  $R.new" | sha256sum -c - >/dev/null 2>&1 || { echo "050_ROAD_POST_GATE_FAIL_NO_MV"; rm -f "$R.new"; exit 1; }
mv "$R.new" "$R"
echo "050_ROAD_OK"
echo "050_APPLIED"
