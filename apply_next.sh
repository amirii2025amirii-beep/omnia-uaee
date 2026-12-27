#!/usr/bin/env bash
# OMNIA automation bridge — apply the next queued change on-device.
# Usage: cd repo && git pull && bash apply_next.sh
# Fail-closed: any guard failure stops without touching tracked files.
set -u
REPO="$(git rev-parse --show-toplevel 2>/dev/null)" || { echo "GUARD_FAILED_NOT_A_REPO"; exit 1; }
cd "$REPO" || { echo "GUARD_FAILED_CD"; exit 1; }
git diff --quiet && git diff --cached --quiet || { echo "DIRTY_TREE_STOP"; exit 1; }
STATE="automation/APPLIED"
touch "$STATE"
for q in automation/queue/*.sh; do
  [ -e "$q" ] || { echo "QUEUE_EMPTY_UP_TO_DATE"; exit 0; }
  id="$(basename "$q" .sh)"
  grep -qx "$id" "$STATE" && continue
  echo "APPLYING: $id"
  bash "$q" || { echo "STEP_FAILED_STOP: $id"; exit 1; }
  echo "$id" >> "$STATE"
  git add -A
  git commit -m "automation: applied $id via apply_next.sh" || { echo "COMMIT_FAILED_STOP: $id"; exit 1; }
  echo "APPLIED_AND_COMMITTED: $id (re-run for next step)"
  git log -1 --oneline
  exit 0
done
echo "ALL_APPLIED_UP_TO_DATE"
