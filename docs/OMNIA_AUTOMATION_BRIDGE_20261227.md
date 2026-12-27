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
