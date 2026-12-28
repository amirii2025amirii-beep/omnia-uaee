#!/usr/bin/env bash
# 014 (self-contained): Phase 98 step 3 receipt - ROADMAP section 14
# records the Module Builder demo (maintainer-approved at the human
# gate), and the demo throwaway dirs are cleaned from TMPDIR.
# Constants embedded (94N-fix). Append-only, checksum-gated.
R="docs/UAEE_ROADMAP_20261226.md"
OLD_ROAD="e028811c3c0d19ab625df60f366397f7d0ac345384d9a0aea6c17b6ba71b980c"
NEW_ROAD="672e6ec54c8b2e2239ea27c7868cf0b26da1b9566099eab4d54c8bb00d1e9ce2"
if grep -q "## 14. Phase 98 step 3 demo" "$R"; then echo "014_ALREADY_PRESENT"; exit 0; fi
if [ ! -f "$R" ]; then echo "014_ROAD_MISSING_FAIL_STOP"; exit 1; fi
echo "$OLD_ROAD  $R" | sha256sum -c - >/dev/null 2>&1 || { echo "014_ROAD_PRE_GATE_FAIL_STOP"; exit 1; }
cp "$R" "$R.new" || { echo "014_CP_FAIL"; exit 1; }
cat >> "$R.new" <<'R14INNER'


## 14. Phase 98 step 3 demo: Module Builder receipt

tools/module_builder.py (ff690bba) executed on-device (2026-12-28, ts
11:47:53) from a maintainer-written JSON spec (ed9e57fd) inside an
ISOLATED throwaway repo; verdict DRAFT_PENDING_HUMAN_REVIEW; typed
stubs slugify + clamp generated (NotImplementedError), draft
stub-raise tests green (2 passed, 1.36s), receipt 0600
(modulebuilder_receipt_20261228-114753.json). Fail-closed behavior is
covered by the step-012 test suite (missing/malformed spec,
out_of_scope, path_escape, no-overwrite of target or draft). Honesty:
stubs are scaffolding, not features; the maintainer writes and
approves all behavior; bootstrap ladder step 3 demo is complete
(design 011, implementation 012, demo 013, receipt 014); R2 stays
open.
R14INNER
echo "$NEW_ROAD  $R.new" | sha256sum -c - >/dev/null 2>&1 || { echo "014_ROAD_POST_GATE_FAIL_NO_MV"; rm -f "$R.new"; exit 1; }
mv "$R.new" "$R"
echo "014_ROAD_OK"
rm -rf "${TMPDIR:-/tmp}"/mb-demo-* 2>/dev/null
echo "014_DEMO_TMP_CLEANUP"
echo "014_APPLIED"
