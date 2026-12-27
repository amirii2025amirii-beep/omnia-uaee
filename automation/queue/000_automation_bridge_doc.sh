#!/usr/bin/env bash
# 000: record the automation bridge doc (idempotent, checksum-guarded)
if [ -f docs/OMNIA_AUTOMATION_BRIDGE_20261227.md ]; then echo "000_ALREADY_PRESENT"; exit 0; fi
cat > docs/OMNIA_AUTOMATION_BRIDGE_20261227.md.new <<'INNER_EOF'
# OMNIA automation bridge (2026-12-27)

This is the automation bridge promised in the roadmap: changes are
delivered to this repository; the maintainer applies them on-device with
two commands, replacing manual copy-paste blocks.

## Usage (on-device, Termux)

    cd "$HOME/JARVIS_INFINITY/jarvis-infinity-v0.5-OMNIA"
    git pull && bash apply_next.sh

## Rules (bound by existing governance)

- Queue steps live in automation/queue/*.sh, numbered, append-only.
- Each step is checksum-guarded and idempotent; on any mismatch it
  stops without replacing the target (fail-closed, same as the manual
  protocol).
- apply_next.sh applies at most ONE step per run, records it in
  automation/APPLIED, commits, and stops. Re-run for the next step.
- Nothing in the queue may modify engine code; document/policy/receipt
  steps only, until the Phase 98 repair-agent gates exist.

## Honesty boundaries

- This bridge automates delivery of changes; it does not bypass the
  compatibility gate (BCP section 3) or human review.
- Steps are still written by the assistant; independent validation
  (R2) remains open.
INNER_EOF
echo "106a81ba1f2fb74b03011d2114eb2c870066756f728df0a8dc8c1561cab3ce1d  docs/OMNIA_AUTOMATION_BRIDGE_20261227.md.new" | sha256sum -c - >/dev/null 2>&1 || { echo "000_CHECKSUM_FAIL_NO_MV"; exit 1; }
mv docs/OMNIA_AUTOMATION_BRIDGE_20261227.md.new docs/OMNIA_AUTOMATION_BRIDGE_20261227.md
echo "000_APPLIED"
