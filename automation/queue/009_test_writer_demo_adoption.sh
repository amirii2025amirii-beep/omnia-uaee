#!/usr/bin/env bash
# 009 (self-contained): Phase 98 step 2 adoption (maintainer-approved
# at the human gate) - Test-Writer demo snapshot case merged into the
# adopted test file, ROADMAP section 13 records the demo receipt, and
# the on-device draft file is cleaned up. Constants embedded (94N-fix).
T="tests/test_demo_repair_target.py"
R="docs/UAEE_ROADMAP_20261226.md"
OLD_TST="d1dae3f00d5cd96ec940d3f642c285300d19b00d2e4aa701a89dc49cd6a4cf52"
NEW_TST="f24d4f5bdc2687753e83da8cdf0ac52c542e1f6f65f4e5b93d684fd2c0496b1f"
OLD_ROAD="857e861b1b2d2a78e27bc268c12c001954998e101c41867a135e17f39ed13007"
NEW_ROAD="e028811c3c0d19ab625df60f366397f7d0ac345384d9a0aea6c17b6ba71b980c"
if grep -q "test_stable_id_snapshot_from_test_writer_draft" "$T" && grep -q "## 13. Phase 98 step 2 demo" "$R"; then
  echo "009_ALREADY_PRESENT"; exit 0
fi
if [ ! -f "$T" ]; then echo "009_TST_MISSING_FAIL_STOP"; exit 1; fi
echo "$OLD_TST  $T" | sha256sum -c - >/dev/null 2>&1 || { echo "009_TST_PRE_GATE_FAIL_STOP"; exit 1; }
cp "$T" "$T.new" || { echo "009_CP_FAIL"; exit 1; }
cat >> "$T.new" <<'T9INNER_TST'


def test_stable_id_snapshot_from_test_writer_draft():
    """Adopted from the Test-Writer demo draft (ROADMAP section 13):
    snapshot of current behavior, maintainer-reviewed."""
    assert stable_id("sample_input_0") == "omnia-07ed393a17f3"
T9INNER_TST
echo "$NEW_TST  $T.new" | sha256sum -c - >/dev/null 2>&1 || { echo "009_TST_POST_GATE_FAIL_NO_MV"; rm -f "$T.new"; exit 1; }
mv "$T.new" "$T"
echo "009_TST_OK"
if [ ! -f "$R" ]; then echo "009_ROAD_MISSING_FAIL_STOP"; exit 1; fi
echo "$OLD_ROAD  $R" | sha256sum -c - >/dev/null 2>&1 || { echo "009_ROAD_PRE_GATE_FAIL_STOP"; exit 1; }
cp "$R" "$R.new" || { echo "009_CP_FAIL"; exit 1; }
cat >> "$R.new" <<'T9INNER_ROAD'


## 13. Phase 98 step 2 demo: Test-Writer draft receipt

tools/test_writer.py (07b7d6f1) executed on-device (2026-12-27, ts
23:14:46) against tools/demo_repair_target.py (893b21d4) with an
exact-path allow-list scope; verdict DRAFT_PENDING_HUMAN_REVIEW; the
draft (tests/test_demo_repair_target_draft.py) proposed one snapshot
test: stable_id("sample_input_0") == "omnia-07ed393a17f3".
Fail-closed checks observed live: a directory-form scope was REJECTED
out_of_scope with exit 2 and no artifacts. Maintainer gate: diff
reviewed; the snapshot case is merged into the adopted test file by
this step; the draft itself is NOT committed (draft-only +
no-overwrite contract honored). Honesty: the Test-Writer drafts tests,
it does not claim coverage or correctness; adoption is a maintainer
decision. Bootstrap ladder step 2 demo complete; step 2 remains
assisted and R2 stays open.
T9INNER_ROAD
echo "$NEW_ROAD  $R.new" | sha256sum -c - >/dev/null 2>&1 || { echo "009_ROAD_POST_GATE_FAIL_NO_MV"; rm -f "$R.new"; exit 1; }
mv "$R.new" "$R"
echo "009_ROAD_OK"
if [ -f tests/test_demo_repair_target_draft.py ]; then rm -f tests/test_demo_repair_target_draft.py && echo "009_DRAFT_CLEANUP"; fi
echo "009_APPLIED"
