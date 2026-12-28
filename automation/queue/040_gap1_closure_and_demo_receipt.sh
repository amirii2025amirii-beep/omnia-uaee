#!/usr/bin/env bash
# 040 (self-contained): GAP #1 closure + Phase 100 live-demo receipt.
# TWO gated artifacts, both fail-closed and idempotent:
# (1) NEW doc docs/OMNIA_L15_OWNERSHIP_DECISION_20261228.md - maintainer
#     decision "OK 23": L15 owner = supersystem 23 Universal Execution
#     Fabric (basis: Target Architecture section 7 + matrix L6->23), the
#     ownership-vs-evidence distinction (Run/Operate textually supported;
#     Install assigned by EXPLICIT maintainer decision, corpus silent;
#     install smoke test = UNKNOWN, gated future work; L15 stays PARTIAL),
#     the LIVE vs NOT STARTED tension recorded as UNRESOLVED, and the
#     assisted-review label (sandbox at 84d8415, NOT independent; R2 open).
# (2) ROADMAP section 19 - receipt of the on-device live Intent Ledger
#     demo at 84d8415 (intent-ce3b94b76c25, PROPOSED by system, APPROVED
#     by human-amir, stays APPROVED; 0600; INTENT_LEDGER_OK; idempotent;
#     907+13; AUDIT_OK; backup 195827; tag omnia-v0.6-intent-demo).
# Phase 101 stays HELD: this record does not unlock it. Checksum-gated
# (doc sha + roadmap old->new), fail-closed, idempotent. 94N-fix.
F="docs/OMNIA_L15_OWNERSHIP_DECISION_20261228.md"
R="docs/UAEE_ROADMAP_20261226.md"
D_SHA="d1fb2d77cf216afc515e9a2db57b047748bceb70bac82842fd94594e2c28bfa5"
R_OLD="a8b2740eb633fded5c5b2240b8ea54b00130ca61add745671cd77e1dead8a6f9"
R_NEW="23ea3daac8b9025e966e761f60a630c6391cdd0c36aa267aa9e6f56368c9ecc7"
if [ -f "$F" ] && grep -q "^## 19\. " "$R"; then echo "040_ALREADY_PRESENT"; exit 0; fi
if [ -f "$F" ] || grep -q "^## 19\. " "$R"; then echo "040_PARTIAL_STATE_FAIL_STOP"; exit 1; fi
if [ ! -f "$F" ] && [ ! -f "$R" ]; then echo "040_INPUTS_MISSING_FAIL_STOP"; exit 1; fi
if [ ! -f "$R" ]; then echo "040_ROADMAP_MISSING_FAIL_STOP"; exit 1; fi
echo "$R_OLD  $R" | sha256sum -c - >/dev/null 2>&1 || { echo "040_ROAD_PRE_GATE_FAIL_STOP"; exit 1; }
mkdir -p docs
cat > "$F.new" <<'D40INNER'
# OMNIA - L15 Ownership Decision (GAP #1 closure) + assisted-review record (2026-12-28)

STATUS: GOVERNED decision record (queue step 040), maintainer decision
2026-12-28 ("OK 23"). Additive: no existing document or module is modified;
the Architecture Reconciliation Matrix (step 032) stays authoritative and
this record annotates its OWNERLESS GAP #1 with the resolution.

## 1. The assisted review - labeled honestly

The reconciliation review of the 9-doc corpus was performed in the
assistant sandbox at commit 84d8415 (2026-12-28) and is NOT an independent
external review; R2 stays open. The review verdict was C
(INSUFFICIENT-EVIDENCE): the corpus never mentions install/deployment in
the 35-supersystem docs, and it offered two defensible candidate mappings.
The maintainer ratified one of them below; the review is the recorded
INPUT, not the authority - the authority is this maintainer decision.

## 2. Decision: OWNERLESS GAP #1 resolved - L15 owner = supersystem 23

L15 (Deployment & Operations, matrix row 42) is assigned to supersystem
23 (Universal Execution Fabric). Documented basis:

- docs/OMNIA_TARGET_ARCHITECTURE_2026.md section 7 (supersystem 23):
  "digital operations; ... device interaction; ... failure recovery;
  outcome recording" - the closest documented responsibility set for
  run/operate of a running instance;
- docs/OMNIA_ARCHITECTURE_RECONCILIATION_MATRIX_20261228.md row L6 maps
  the Execution Engine to 23 Universal Execution Fabric; L15 depends on
  L6 and operates the artifacts L6 produces.

The taxonomy stays 35 supersystems; no 36th entry is created. The gap
recorded in matrix section 2 ("OWNERLESS GAP #1") is RESOLVED at the
OWNERSHIP level as of this decision.

## 3. Ownership vs operational evidence - the maintainer's distinction

- Run / Operate: textually SUPPORTED (evidence in section 2).
- Install: assigned by EXPLICIT MAINTAINER DECISION only. The corpus is
  silent on installation; no document claims install capability. This
  decision must NOT be read as "install is implemented or operational".
- Install smoke test: UNKNOWN - it does not exist yet; it is gated future
  work (queue step 041+). Until it exists, L15 remains PARTIAL and no
  operational-deployment claim may be recorded anywhere.

## 4. Unresolved finding recorded (LIVE vs NOT STARTED tension)

docs/OMNIA_SEVEN_DOMAINS_35_SUPERSYSTEMS_20261228.md section 5 states
"All others: NOT STARTED", while the matrix records L6 (supersystem 23,
Universal Execution Fabric) as LIVE. Section 5 describes itself as
"selected, not exhaustive", but the words "All others" contradict the
LIVE status of 23. Recorded here as an UNRESOLVED finding; any correction
to that document is gated future work (append-only discipline).

## 5. Gate board after this step

- GAP #1 (L15 ownership): CLOSED (decision recorded; install smoke test
  remains UNKNOWN; L15 status stays PARTIAL)
- R1: CLOSED (step 038; public Gist published)
- Demo 039 (live Intent Ledger): CLOSED (tag omnia-v0.6-intent-demo)
- R2: OPEN
- Phase 101 (Proof-Carrying Receipts): still HELD - it requires a fresh,
  explicit maintainer gate ("OK 101") and is not unlocked by this record.

Honesty: this record changes no behavior, no code and no taxonomy file;
it closes a DECISION gap, not a capability gap.
D40INNER
echo "$D_SHA  $F.new" | sha256sum -c - >/dev/null 2>&1 || { echo "040_DOC_CHECKSUM_FAIL_NO_MV"; rm -f "$F.new"; exit 1; }
mv "$F.new" "$F"
cp "$R" "$R.new" || { echo "040_CP_FAIL"; rm -f "$F"; exit 1; }
cat >> "$R.new" <<'R40INNER'

## 19. Receipt: Phase 100 live demo - a real human-gated intent in the Intent Ledger

Queue step 039 shipped tools/run_intent_demo.py (no engine change) and the
maintainer ran the demo ON-DEVICE at commit 84d8415 (2026-12-28): intent
intent-ce3b94b76c25 was PROPOSED by author "system" and APPROVED by
"human-amir" (approver independent of the proposer; the module itself
rejects system->system transitions), then intentionally left at APPROVED -
DELEGATE is recorded only when real execution starts. Ledger facts:
~/.omnia/GOALS.json, mode 0600, verify() verdict INTENT_LEDGER_OK (2
entries, hash chain + every signature recomputed), file sha256
e0a9f53e5f125b4148f3559cabfcf9277e960d4bb5fbf3c4cbfcc35cde598199; the
second run reported INTENT_ALREADY_PRESENT (idempotent, same sha). Device
evidence: 039_APPLIED; full suite 907 passed + 13 subtests; governance
audit AUDIT_OK; backup omnia-backup-20261228-195827.bundle; tag
omnia-v0.6-intent-demo. Module quirk recorded honestly: the intents()
projection drops statement_digest after the first transition, so the demo
scans full entries() for idempotency; fixing the projection is gated
future work. Honesty: GOALS.json is still not wired into any engine loop;
this receipt proves recording + an independent human gate + a verifiable
chain, NOT delegation automation. R2 stays open.
R40INNER
echo "$R_NEW  $R.new" | sha256sum -c - >/dev/null 2>&1 || { echo "040_ROAD_POST_GATE_FAIL_NO_MV"; rm -f "$R.new"; rm -f "$F"; exit 1; }
mv "$R.new" "$R"
echo "040_DOC_OK"
echo "040_ROAD_OK"
echo "040_APPLIED"
