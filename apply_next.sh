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
