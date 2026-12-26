# OMNIA / UAEE ONBOARDING — one-command setup (Phase 96)

Date: 2026-12-26. Audience: a maintainer or reviewer on a clean
Termux/Android device (Python >= 3.10).

## 1. What this product is

OMNIA is a trust-governance and multi-AI orchestration
infrastructure with an evidence engine (UAEE): manifest-anchored,
fail-closed, append-only. It is not a chatbot.

## 2. One-command setup

Prerequisites (Termux): `pkg install git python` and
`pip install pytest` (the installer refuses to run without
pytest, fail-closed).

    bash install_omnia.sh

Optional, only on a device holding the UAEE evidence corpus:

    bash install_omnia.sh --full-audit

## 3. What the setup verifies (and what it cannot)

Default mode proves, with no user data: the full pytest suite
green, and a synthetic end-to-end chain - manifest build,
UNKNOWN status, live rehash -> SUPPORTED, authorization gate
(DENY without policy, ALLOW with policy + human approval),
two-node federation (1 appended, 0 conflicts). It writes
~/omnia_setup_receipt_<ts>.json (mode 0600) containing the demo
receipt, the pytest tail, and its own sha256.

It cannot audit device-specific evidence on a clean device:
--full-audit re-runs the 260-link live sweep into a fresh
evaluate_sweep_96_*.json receipt and fails closed
(AUDIT_DATA_MISSING) if ~/uaee_inventory is absent. The 94P
single-source caveat applies (see docs/UAEE_ROADMAP_20261226.md,
section 2): a green sweep proves the verification chain is
healthy, not the independent historical truth of every claim.

## 4. Reading the output

- PYTEST: "<N> passed" - the regression gate (fail-closed).
- DEMO: UNKNOWN -> SUPPORTED -> ALLOW plus federation counts.
- RECEIPT_SHA256: hash of the setup receipt just written.
- SETUP96_DONE: success marker. Any "SETUP_FAIL:<CODE>" is a
  fail-closed stop; fix the named cause and re-run.

## 5. Recovery from backups

Bundles live on shared storage as
omnia-backup-YYYYMMDD-HHMMSS.bundle. Restore into a fresh
clone with `git clone <bundle> <dir>`. Newest bundle at the
time of writing: omnia-backup-20261226-203301.bundle @ 2f250a2
(Phase 95S).

## 6. Key boundaries (honesty)

- Receipts under ~/uaee_inventory are append-only, mode 0600;
  never edit, move, or merge them.
- Nothing here establishes market value, external attestation,
  or third-party audit (see the roadmap NOT_ESTABLISHED list).
- Keys come from env or 0600 files; never commit them.
- The competitive-study uniqueness claim is [D] until
  independently falsification-tested (roadmap R1).
