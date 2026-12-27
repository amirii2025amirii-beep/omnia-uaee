#!/usr/bin/env bash
# 005 (self-contained): deliver tools/demo_repair_cycle.sh - the Phase 98
# controlled-demo script (run manually ONCE; injects a failure ONLY inside
# an isolated worktree, runs the full repair cycle, never merges).
# Checksum-guarded, fail-closed, idempotent.
F="tools/demo_repair_cycle.sh"
D_SHA="e74dff090dde76a370c587bbb4e6c8890c465354852e9d39c0d99d8f980fb312"
if [ -f "$F" ]; then echo "005_ALREADY_PRESENT"; exit 0; fi
mkdir -p tools
cat > "$F.new" <<'D5INNER'
#!/usr/bin/env bash
# Phase 98 controlled demo (run manually once): the full repair cycle in an
# isolated worktree. Master is never touched; nothing is merged; the injected
# failure lives only inside the demo worktree.
set -u
REPO="$(git rev-parse --show-toplevel 2>/dev/null)" || { echo "DEMO_GUARD_NOT_A_REPO"; exit 1; }
cd "$REPO" || exit 1
git diff --quiet && git diff --cached --quiet || { echo "DEMO_DIRTY_TREE_STOP"; exit 1; }
WT="$(mktemp -d "${TMPDIR:-/tmp}/omnia-demo-repair-XXXXXX")"
git worktree add -f "$WT" HEAD >/dev/null 2>&1 || { echo "DEMO_WORKTREE_FAIL"; exit 1; }
mkdir -p "$WT/tools" "$WT/tests"
cat > "$WT/tools/demo_repair_target.py" <<'EOF'
import hashlib


def stable_id(text):
    """Demo target (Phase 98): deterministic short id."""
    return text[::-1]  # BUG: reversed instead of hashed
EOF
cat > "$WT/tests/test_demo_repair_target.py" <<'EOF'
import hashlib

from tools.demo_repair_target import stable_id


def test_stable_id_deterministic_hash():
    text = "omnia"
    want = "omnia-" + hashlib.sha256(text.encode()).hexdigest()[:12]
    assert stable_id(text) == want
EOF
(cd "$WT" && git add -A && git -c user.name="OMNIA Demo" -c user.email="omnia-demo@users.noreply.github.com" commit -qm "demo: inject failing test + buggy target (isolated worktree only)") || { echo "DEMO_COMMIT_FAIL"; exit 1; }
cat > "$WT/proposed.patch" <<'EOF'
diff --git a/tools/demo_repair_target.py b/tools/demo_repair_target.py
--- a/tools/demo_repair_target.py
+++ b/tools/demo_repair_target.py
@@ -1,6 +1,6 @@
 import hashlib
 
 
 def stable_id(text):
     """Demo target (Phase 98): deterministic short id."""
-    return text[::-1]  # BUG: reversed instead of hashed
+    return "omnia-" + hashlib.sha256(text.encode()).hexdigest()[:12]
EOF
(cd "$WT" && python tools/repair_loop.py --patch "$WT/proposed.patch" --scope tools/demo_repair_target.py --target-tests tests/test_demo_repair_target.py)
DEMO_EXIT=$?
echo "DEMO_EXIT=$DEMO_EXIT (0 = PROPOSED_PENDING_HUMAN_GATE, 2 = rejected)"
echo "Demo worktree kept for inspection: $WT"
echo "Next: maintainer reviews; adoption to master happens via the next queue step ONLY after explicit approval."
D5INNER
echo "$D_SHA  $F.new" | sha256sum -c - >/dev/null 2>&1 || { echo "005_CHECKSUM_FAIL_NO_MV"; rm -f "$F.new"; exit 1; }
mv "$F.new" "$F"
chmod +x "$F"
echo "005_APPLIED"
