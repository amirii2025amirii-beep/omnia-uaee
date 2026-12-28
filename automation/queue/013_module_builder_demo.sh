#!/usr/bin/env bash
# 013 (self-contained): bootstrap step 3 controlled demo -
# tools/demo_module_builder.sh (spec -> typed stubs -> stub-raise tests
# in an ISOLATED throwaway repo; real repo untouched). Checksum-guarded,
# fail-closed, idempotent. Constants embedded (94N-fix).
F="tools/demo_module_builder.sh"
D_SHA="8db8c14b6499b0fc2f80f47d7874d49c183539628d45fbf70fa9ab9158164d9f"
if [ -f "$F" ]; then echo "013_ALREADY_PRESENT"; exit 0; fi
mkdir -p tools
cat > "$F.new" <<'D13INNER'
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
D13INNER
echo "$D_SHA  $F.new" | sha256sum -c - >/dev/null 2>&1 || { echo "013_CHECKSUM_FAIL_NO_MV"; rm -f "$F.new"; exit 1; }
chmod +x "$F.new"
mv "$F.new" "$F"
echo "013_APPLIED"
