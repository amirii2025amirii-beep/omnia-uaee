#!/usr/bin/env bash
# Controlled Module Builder demo (Phase 98, bootstrap step 3).
# Everything happens in an ISOLATED throwaway repo under $TMPDIR;
# the real repository is never touched. The demo writes a
# maintainer-style JSON spec, runs tools/module_builder.py, shows the
# generated stub module and runs its stub-raise draft tests.
set -u
REPO="$(cd "$(dirname "$0")/.." && pwd)"
T="${TMPDIR:-/tmp}/mb-demo-$$"
mkdir -p "$T/repo/tools" "$T/repo/tests" "$T/receipts"

cat > "$T/spec.json" <<'SPEC'
{
  "path": "tools/demo_mb_target.py",
  "docstring": "Demo target for the Module Builder (Phase 98 step 3).",
  "functions": [
    {"name": "slugify", "args": [{"name": "text", "type": "str"}],
     "returns": "str", "docstring": "Lowercase and hyphen-join words."},
    {"name": "clamp", "args": [{"name": "n", "type": "int"},
     {"name": "lo", "type": "int"}, {"name": "hi", "type": "int"}],
     "returns": "int", "docstring": "Clamp n into [lo, hi]."}
  ]
}
SPEC

export OMNIA_RECEIPT_DIR="$T/receipts"
export OMNIA_REPO_ROOT="$T/repo"

echo "=== 1. module_builder run (spec written by the maintainer) ==="
python3 "$REPO/tools/module_builder.py" --spec "$T/spec.json" --allowed-scope tools/demo_mb_target.py
RC=$?
echo "BUILDER_EXIT=$RC (0 = DRAFT_PENDING_HUMAN_REVIEW, 2 = rejected)"

echo "=== 2. generated stub module ==="
cat "$T/repo/tools/demo_mb_target.py"

echo "=== 3. receipt mode (must be 0600) ==="
ls -l "$T/receipts"

echo "=== 4. stub-raise draft tests ==="
python3 -m pytest "$T/repo/tests/test_demo_mb_target_draft.py" -q
TRC=$?
echo "TEST_EXIT=$TRC"

echo "DEMO_EXIT=$RC (0 = DRAFT_PENDING_HUMAN_REVIEW, 2 = rejected)"
echo "Demo artifacts kept for inspection: $T"
