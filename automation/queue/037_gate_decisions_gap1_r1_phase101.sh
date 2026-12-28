#!/usr/bin/env bash
# 037 (self-contained): maintainer gate decisions recorded (2026-12-28):
# (1) OWNERLESS GAP #1 (L15 in the 35 taxonomy) stays OPEN - DEFERRAL
# pending the external reconciliation review; no exception, no 36th
# supersystem; (2) phase 101 (Proof-Carrying Receipts) is HELD until
# both GAP #1 and R1 (Public Gist URL) resolve; (3) R1 not created
# yet, step-010 reservation stays open. New decision-record doc,
# checksum-gated, fail-closed, idempotent. Constants embedded (94N-fix).
F="docs/OMNIA_GAP1_AND_PHASE100_GATES_DECISION_20261228.md"
D_SHA="d0d8953847fd76403e8578ea6351ff76ae6dd3e2ac1d7f670460012f5457bd4d"
if [ -f "$F" ]; then echo "037_ALREADY_PRESENT"; exit 0; fi
mkdir -p docs
cat > "$F.new" <<'GD37INNER'
# OMNIA Gate Decisions - GAP #1 deferral + phase 101 hold (2026-12-28)

STATUS: GOVERNED decision record (queue step 037), maintainer decision
2026-12-28. Additive: no existing document or module is modified; the
reconciliation matrix (step 032) stays authoritative and this record
annotates its OWNERLESS GAP #1 outcome.

## Decision 1 - OWNERLESS GAP #1 stays OPEN (deferred)

L15 (Deployment & Operations) has no owner in the 35-number target
taxonomy. The maintainer decision is DEFERRAL: no documented exception
is recorded, the taxonomy is NOT extended to 36 supersystems, and the
gap is marked OPEN pending the external reconciliation review
(Trumox). Resolution authority: the external review output, converted
into a gated queue step (038+), then the maintainer's final human
gate. Until then: neither option may be recorded anywhere else; any
document claiming an L15 owner or a 36th supersystem is not governed.

## Decision 2 - phase 101 is HELD

Proof-Carrying Receipts (extending the receipt schema with
OBSERVED / INFERRED / UNKNOWN) is held until BOTH gates resolve:
(1) OWNERLESS GAP #1 above, and (2) R1 - the Public Gist URL (queue
step 010 reservation) exists and is recorded. The maintainer's
explicit go for 101 must come AFTER those, as a fresh gate.

## Decision 3 - R1 status

The Public Gist has NOT been created yet. R1 stays open. When created,
its URL is recorded in a gated queue step that closes the step-010
reservation.

Honesty: this record changes no behavior; it closes no gap; it only
makes three gate states explicit and prevents silent drift. R2 stays
open.
GD37INNER
echo "$D_SHA  $F.new" | sha256sum -c - >/dev/null 2>&1 || { echo "037_CHECKSUM_FAIL_NO_MV"; rm -f "$F.new"; exit 1; }
mv "$F.new" "$F"
echo "037_APPLIED"
