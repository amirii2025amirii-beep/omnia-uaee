#!/usr/bin/env bash
# 033 (self-contained): Intent Ledger design doc (Phase 100, maintainer
# gate CLEARED 2026-12-28): the gated GOALS.json ledger - append-only,
# hash-chained, ReceiptSigner-signed record of HUMAN intents with a
# fail-closed status machine (PROPOSED -> APPROVED -> DELEGATED ->
# ACHIEVED | BLOCKED; REJECTED/REVOKED terminal; no self-service by
# the system author). Additive: no existing module modified. New doc,
# checksum-gated, fail-closed, idempotent. Constants embedded (94N-fix).
F="docs/OMNIA_INTENT_LEDGER_DESIGN_20261228.md"
D_SHA="0000000000000000000000000000000000000000000000000000000000000000"
if [ -f "$F" ]; then echo "033_ALREADY_PRESENT"; exit 0; fi
mkdir -p docs
cat > "$F.new" <<'IL33INNER'
# OMNIA Phase 100 — Intent Ledger Design (the gated GOALS.json ledger)

STATUS: DRAFT design, governed (queue step 033). Human gate CLEARED by
the maintainer on 2026-12-28 ("اوکی فاز ۱۰۰"). Implementation follows
in queue step 034; the receipt follows in a later step only after real
on-device results exist. BINDING additive: no existing module is
modified; the 15 base subsystem architecture is untouched; R2 stays
open.

## 1. Problem

The recorded vision corpus (steps 025-032) demands Intent-to-Reality
(supersystem 21, seed) and Human Sovereignty (immutable principle 10).
But in the live engine every governed ledger records what the system
DOES — tasks (governed_task_registry), progress (progress_ledger,
phase 93), cycles (cycle_engine, phase 94A) — nothing records the
HUMAN goal that authorizes machine work. There is no first-class
answer to: "which human asked for this, when did a human approve it,
and what is the intent's current standing?"

## 2. Design in one paragraph

A single append-only, hash-chained, signed JSON ledger — GOALS.json —
records human intents. Entries are signed by the device ReceiptSigner
(same contract as receipts: HMAC-SHA256 or Ed25519, alg recorded per
entry). The status machine is fail-closed:
PROPOSED -> APPROVED -> DELEGATED -> ACHIEVED | BLOCKED, with REJECTED
(from PROPOSED/APPROVED) and REVOKED (from any non-terminal state) as
terminal gates. Every entry carries the verbatim goal statement plus
its sha256 statement_digest (so receipts/evidence can reference the
intent without copying the text into logs), the author (who proposed),
the actor (who moved it), a human_gate record, timestamps and the
chain fields (prev_hash, entry_hash, signature).

## 3. Fail-closed rules (v1)

1. **0600 storage**: GOALS.json lives device-local (default
   ~/.omnia/GOALS.json) and must be mode 0600; otherwise the loader
   fails closed with LEDGER_FILE_BAD_MODE (same discipline as the
   signing-key policy, step 022/023).
2. **No self-service**: an intent proposed by the system author
   ("system") can NEVER be approved, delegated, marked or revoked by
   "system" (INTENT_SELF_TRANSITION_FAIL). Every transition beyond
   PROPOSED requires a non-empty actor string
   (INTENT_ACTOR_REQUIRED).
3. **No illegal transitions**: the transition table is explicit;
   anything else fails with INTENT_BAD_TRANSITION. Terminal states are
   immutable (INTENT_TERMINAL).
4. **Chain + signature verification on load**: every construction of
   the ledger from disk recomputes the full chain and verifies every
   signature and FAILS CLOSED on the first broken link
   (INTENT_CHAIN_BROKEN / INTENT_DIGEST_MISMATCH /
   INTENT_SIGNATURE_INVALID).
5. **No deletion, ever**: correction is a new entry (REJECTED /
   REVOKED), never an edit.

## 4. What v1 deliberately does NOT do (honesty)

- Delegation is human-gated: the system cannot move an intent to
  DELEGATED by itself. Automation of delegation is recorded as gated
  future work (would need its own policy + receipt + tests).
- The ledger does not execute anything; it records sovereign intent.
  Wiring it into governed_task_registry / progress_ledger / cycle
  engine is future additive work, each with its own gate.
- The statement is stored verbatim on the human's own device; no
  cross-device sync, no federation transport of intents in v1.
- No claim of uniqueness vs. any external system; R2 open.

## 5. Acceptance rule (4-part, per the reconciliation matrix)

1. Behavioral tests: tests/test_intent_ledger.py — happy path,
   no-self-approve, bad transitions, required actor, 0600 +
   persistence + reload, tamper detection, bad-mode fail-closed,
   terminal states (8 tests).
2. Receipt format: entries carry alg + signature and the file carries
   the version tag; 0600 enforced.
3. Auditor-checkable: governance_audit.py already checks queue/ROADMAP
   hygiene; the ledger adds its own verify() (chain + signatures)
   re-runnable at any time.
4. Fail-closed guard: every violation mode above raises
   IntentLedgerError with an actionable code; nothing degrades
   silently.

## 6. Mapping to the architecture

- Vision layer: Intent-to-Reality engine (supersystem 21, seed ->
  first live record-keeping half; the "Intent" side, not yet the
  "Reality" side).
- Immutable principles: Human Sovereignty (10), Evidence-First (5),
  Versioned Evolution (8), Additive Evolution (1).
- Reconciliation matrix (step 032): owner L2/L4 family (Intent Engine
  and Execution Planner consume intents; the ledger is the source of
  truth they must consult).
IL33INNER
echo "$D_SHA  $F.new" | sha256sum -c - >/dev/null 2>&1 || { echo "033_CHECKSUM_FAIL_NO_MV"; rm -f "$F.new"; exit 1; }
mv "$F.new" "$F"
echo "033_APPLIED"
