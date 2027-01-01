#!/usr/bin/env bash
# 060 (self-contained): fix the apply_next.sh ALREADY_PRESENT footgun
# (2026-12-30 incident, commit 93f3cae: re-running apply_next swept ALL
# untracked files - including quarantined UAEE assets - into the step
# commit, and a tag briefly pushed them to the public remote).
# Two fail-closed fixes to apply_next.sh (in place, atomic .new+mv):
#   (1) untracked guard: before applying, ONLY automation/queue/*.sh may
#       be untracked; anything else stops with UNTRACKED_FILES_STOP.
#   (2) the step commit contains only the current queue script,
#       automation/APPLIED and files the step itself created/modified;
#       queued scripts of FUTURE steps are never swept in.
# Regression-tested in a fresh clone (anchor 484501e):
#   TEST A: untracked sensitive file -> UNTRACKED_FILES_STOP, exit 1,
#           no commit, file left untouched.
#   TEST B: synthetic step + future-step script present -> commit has
#           exactly 3 files (step script + artifact + APPLIED), future
#           script stays untracked and uncommitted.
#   TEST C: rerun behaves as before (idempotent steps, UP_TO_DATE).
# Anchor: 484501e (queue steps 042..059; step 059 = task lifecycle
# registry port pilot, 997+13 tests).
D1="apply_next.sh"
D1_SHA_NEW="1426dea23dd80333fe530192eebfd6bb3928a486f5925d4ff7c61ae99fabb2c1"
if [ -f "$D1" ] && echo "$D1_SHA_NEW  $D1" | sha256sum -c - >/dev/null 2>&1; then echo "060_ALREADY_PRESENT"; exit 0; fi
rm -f "$D1.new"
if [ -f "$D1.new" ]; then echo "060_PARTIAL_STATE_FAIL_STOP"; exit 1; fi
cat > "$D1.new" <<'P60ANX'
#!/usr/bin/env bash
# OMNIA automation bridge — apply the next queued change on-device.
# Usage: cd repo && git pull && bash apply_next.sh
# Fail-closed: any guard failure stops without touching tracked files.
# 060-fix (2026-12-30 incident, commit 93f3cae): (1) untracked guard — before
# applying, ONLY automation/queue/*.sh may be untracked; any other untracked
# file stops the run (the old version swept untracked files into the step
# commit on re-run, which briefly pushed quarantined UAEE assets publicly).
# (2) the step commit contains only: the current queue script,
# automation/APPLIED, and files the step itself created/modified — the queued
# scripts of FUTURE steps are never swept into this commit.
set -u
REPO="$(git rev-parse --show-toplevel 2>/dev/null)" || { echo "GUARD_FAILED_NOT_A_REPO"; exit 1; }
cd "$REPO" || { echo "GUARD_FAILED_CD"; exit 1; }
git diff --quiet && git diff --cached --quiet || { echo "DIRTY_TREE_STOP"; exit 1; }
UNTRACKED_OUTSIDE=$(git ls-files --others --exclude-standard | grep -v -e '^automation/queue/[^/]*\.sh$' -e '^automation/APPLIED$' || true)
if [ -n "$UNTRACKED_OUTSIDE" ]; then
  echo "UNTRACKED_FILES_STOP: clean or remove these before applying:"
  printf '%s\n' "$UNTRACKED_OUTSIDE"
  exit 1
fi
STATE="automation/APPLIED"
touch "$STATE"
for q in automation/queue/*.sh; do
  [ -e "$q" ] || { echo "QUEUE_EMPTY_UP_TO_DATE"; exit 0; }
  id="$(basename "$q" .sh)"
  grep -qx "$id" "$STATE" && continue
  echo "APPLYING: $id"
  PRE_UNTRACKED=$(git ls-files --others --exclude-standard | grep -v -e "^automation/queue/$id.sh\$" -e '^automation/APPLIED$' | sort || true)
  bash "$q" || { echo "STEP_FAILED_STOP: $id"; exit 1; }
  echo "$id" >> "$STATE"
  git add -A
  if [ -n "$PRE_UNTRACKED" ]; then
    printf '%s\n' "$PRE_UNTRACKED" | while IFS= read -r p; do
      [ -n "$p" ] || continue
      git restore --staged -- "$p" 2>/dev/null || git rm --cached -q -- "$p" 2>/dev/null || true
    done
  fi
  git diff --cached --quiet && { echo "NOTHING_TO_COMMIT_STOP: $id"; exit 1; }
  git commit -m "automation: applied $id via apply_next.sh" || { echo "COMMIT_FAILED_STOP: $id"; exit 1; }
  echo "APPLIED_AND_COMMITTED: $id (re-run for next step)"
  git log -1 --oneline
  exit 0
done
echo "ALL_APPLIED_UP_TO_DATE"
P60ANX
echo "$D1_SHA_NEW  $D1.new" | sha256sum -c - >/dev/null 2>&1 || { echo "060_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new"; exit 1; }
bash -n "$D1.new" || { echo "060_SYNTAX_FAIL_NO_MV"; rm -f "$D1.new"; exit 1; }
mv "$D1.new" "$D1"
chmod 755 "$D1"
python tools/test_inventory.py | python3 -c "
import json, sys
d = json.load(sys.stdin)
t = d['totals']
ok = (t['files'] == 150 and t['tests'] == 997 and t['mock_call_sites'] == 11)
if not ok:
    print('060_INVARIANT_FAIL: total=%d/%d/%d' % (t['files'], t['tests'], t['mock_call_sites']))
    sys.exit(1)
print('060_INVARIANT_OK: 150/997/11 (apply_next fix, test counts unchanged)')
" || { echo "060_INVARIANT_GATE_FAIL"; exit 1; }
echo "060_APPLY_NEXT_OK"
echo "060_APPLIED"
