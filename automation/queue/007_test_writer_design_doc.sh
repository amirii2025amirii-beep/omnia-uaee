#!/usr/bin/env bash
# 007 (self-contained): bootstrap step 2 design doc - Test-Writer
# (tools/test_writer.py). Checksum-guarded, fail-closed, idempotent.
F="docs/OMNIA_TEST_WRITER_DESIGN_20261227.md"
T_SHA="7bdec344bc35df237206c19d881b3cb32f2f006063ccc8b3d66e321c0f9ecad3"
if [ -f "$F" ]; then echo "007_ALREADY_PRESENT"; exit 0; fi
mkdir -p docs
cat > "$F.new" <<'T7INNER'
# OMNIA Test-Writer - design (Phase 98, bootstrap step 2, 2026-12-27)

Extends the completed step 1 (repair agent). Assisted scenario: the
tool DRAFTS tests; the maintainer reviews; nothing reaches master
without the full cycle (target tests -> FULL suite -> receipt -> human
gate), exactly as in step 1.

## 1. What the tool does

    python tools/test_writer.py --module <path>

- Parses the module with `ast` (no import execution, no side effects).
- For every public function (no leading underscore), emits one draft
  test: a representative call, a no-crash assertion, and a snapshot of
  the actual return value recorded as the expected value.
- Output: a DRAFT file path printed + written to the worktree/repo as
  `tests/test_<module>_draft.py`; verdict DRAFT_PENDING_HUMAN_REVIEW.
- The draft is a proposal. Green tests alone never adopt it.

## 2. Fail-closed rules

- Missing / non-importable module path: rejected with a receipt.
- Draft for a path outside the declared allowed scope: rejected.
- Refuses to overwrite an existing test file.
- Every run writes a 0600 receipt (~/uaee_inventory).

## 3. Honesty boundaries

- The tool does not claim coverage, correctness, or completeness;
  a draft is a starting point for the maintainer, nothing more.
- Deterministic snapshot tests can enshrine current behavior,
  including bugs; adoption is a maintainer decision, and behavior
  changes still go through the BCP compatibility gate.
- No automatic merge; no self-granted permissions (PA2 rule 1).

## 4. Deliverables and acceptance

- tools/test_writer.py + behavioral tests (including: missing module
  rejected, out-of-scope rejected, existing file not overwritten,
  draft written and verdict DRAFT_PENDING_HUMAN_REVIEW).
- One controlled demo recorded in the ROADMAP (section 13).
T7INNER
echo "$T_SHA  $F.new" | sha256sum -c - >/dev/null 2>&1 || { echo "007_CHECKSUM_FAIL_NO_MV"; rm -f "$F.new"; exit 1; }
mv "$F.new" "$F"
echo "007_APPLIED"
