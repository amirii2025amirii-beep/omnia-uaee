#!/usr/bin/env bash
# Controlled Design Drafter demo (Phase 98, bootstrap step 4).
# Everything happens in an ISOLATED throwaway repo under $TMPDIR;
# the real repository is never touched. The demo writes a
# maintainer-style JSON outline, runs tools/design_drafter.py, shows
# the generated draft document and checks the 0600 receipt.
set -u
REPO="$(cd "$(dirname "$0")/.." && pwd)"
T="${TMPDIR:-/tmp}/dd-demo-$$"
mkdir -p "$T/repo/docs" "$T/receipts"

cat > "$T/outline.json" <<'OUTLINE'
{
  "path": "docs/DEMO_STEP4_DESIGN.md",
  "title": "Demo design draft (Phase 98 step 4)",
  "sections": [
    {"heading": "Goal", "bullets": [
      "Show the maintainer-written outline becomes a reviewable draft.",
      "Drafts never adopt themselves."]},
    {"heading": "Checks", "bullets": [
      "Fail-closed on missing/malformed outline, scope, escape, overwrite.",
      "0600 receipt on every run."]}
  ]
}
OUTLINE

export OMNIA_RECEIPT_DIR="$T/receipts"
export OMNIA_REPO_ROOT="$T/repo"

echo "=== 1. design_drafter run (outline written by the maintainer) ==="
python3 "$REPO/tools/design_drafter.py" --outline "$T/outline.json" --allowed-scope docs/DEMO_STEP4_DESIGN.md
RC=$?
echo "DRAFTER_EXIT=$RC (0 = DRAFT_PENDING_HUMAN_REVIEW, 2 = rejected)"

echo "=== 2. generated draft document ==="
cat "$T/repo/docs/DEMO_STEP4_DESIGN.md"

echo "=== 3. receipt mode (must be 0600) ==="
ls -l "$T/receipts"

echo "DEMO_EXIT=$RC (0 = DRAFT_PENDING_HUMAN_REVIEW, 2 = rejected)"
echo "Demo artifacts kept for inspection: $T"
