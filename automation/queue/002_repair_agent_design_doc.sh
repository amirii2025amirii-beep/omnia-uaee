#!/usr/bin/env bash
# 002 (rev 2, self-contained): record the Phase 98 Repair Agent design doc.
# Lesson 94N-fix: queue scripts must embed their constants; no reliance
# on generator-shell variables. Checksum-guarded, fail-closed, idempotent.
F="docs/OMNIA_REPAIR_AGENT_DESIGN_20261227.md"
DOC_SHA="b833374f81ed800c46e047a1e7d93539a6b2327cac3cd9a8c038150dd9beb99e"
if [ -f "$F" ]; then echo "002_ALREADY_PRESENT"; exit 0; fi
cat > "$F.new" <<'INNER_EOF'
# OMNIA Repair Agent - design (Phase 98, 2026-12-27)

Step 1 of the accepted bootstrap ladder (assisted scenario): the
assistant PROPOSES patches; the device DETECTS, ISOLATES, TESTS,
RECEIPTS; the maintainer holds the human gate. Full self-repair is NOT
claimed; it depends on the Cognitive Core and stays out of scope here.

## 1. Repair cycle (fail-closed at every station)

DETECT -> ISOLATE -> PROPOSE -> TEST -> RECEIPT -> HUMAN GATE

- DETECT: a failing pytest run (captured output), never a guess.
- ISOLATE: a dedicated worktree at current HEAD; tracked files outside
  the worktree are never touched.
- PROPOSE: patch as a unified diff, produced by the assistant; the
  assistant executes nothing on the device.
- TEST: target tests first, then the FULL pytest suite (the BCP
  compatibility gate); re-run, never assumed.
- RECEIPT: 0600 file in ~/uaee_inventory recording sha256 of patch,
  test results, and the decision.
- HUMAN GATE: only explicit maintainer approval merges a patch; green
  tests alone never merge.

## 2. Rejection criteria (no force-fit)

- Any previously-green test failing under the patch: rejected.
- Full pytest suite not green: rejected.
- Patch touching files outside the declared target scope: rejected.
- Three consecutive rejections for one failure: stop and report; no
  fourth attempt without a maintainer decision.

## 3. Honesty boundaries

- The assistant is a proposer only; verdicts come from on-device tests
  and the maintainer.
- No automatic merge, no self-granted permissions (PA2 rule 1), no
  changes to engine code outside the declared scope.
- R2 independent attestation remains open and is not advanced by this
  design.
- Compatibility gate (BCP section 3) applies before anything reaches
  master.

## 4. Deliverables and acceptance

- tools/repair_loop.py + behavioral tests, including fail-closed cases
  (malformed patch, failing suite, out-of-scope touch -> rejected and
  receipted, nothing merged).
- One controlled demo: an injected failing test, a proposed patch,
  the full cycle, and its receipt - recorded in the ROADMAP.
INNER_EOF
echo "$DOC_SHA  $F.new" | sha256sum -c - >/dev/null 2>&1 || { echo "002_CHECKSUM_FAIL_NO_MV"; rm -f "$F.new"; exit 1; }
mv "$F.new" "$F"
echo "002_APPLIED"
