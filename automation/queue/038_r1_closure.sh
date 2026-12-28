#!/usr/bin/env bash
# 038 (self-contained): R1 closure - the Public Verification Index is
# live (maintainer-published 2026-12-28, gist 69dbbbecc4d96dc2c880bab18a2d73fd
# after external technical review); fresh on-device verification at the
# reference commit 02e7cea (907 passed + 13 subtests, AUDIT_OK);
# gate states updated: R1 CLOSED, GAP #1 OPEN with deadline (end of
# next session), phase 101 still HELD. Closes the queue step 010
# reservation. New doc, checksum-gated, fail-closed, idempotent.
# Constants embedded (94N-fix).
F="docs/OMNIA_R1_CLOSURE_20261228.md"
D_SHA="b029d7475f823e129f94dff74654b635e85ed3bc2c442d94f45d5b972302ea7b"
if [ -f "$F" ]; then echo "038_ALREADY_PRESENT"; exit 0; fi
mkdir -p docs
cat > "$F.new" <<'R138INNER'
# OMNIA R1 Closure — the Public Verification Index is live (2026-12-28)

STATUS: GOVERNED record (queue step 038), maintainer-published.
Additive: no existing document or module is modified. This record
closes the queue step 010 reservation (public sharing URL) and
updates the gate states from
docs/OMNIA_GAP1_AND_PHASE100_GATES_DECISION_20261228.md.

## R1 — CLOSED

The Public Verification Index was created and published by the
maintainer on 2026-12-28:

URL: https://gist.github.com/amirii2025amirii-beep/69dbbbecc4d96dc2c880bab18a2d73fd

The index lists the 9-doc governed corpus, the live capabilities with
per-claim evidence paths, the recorded fail-closed event
(033_CHECKSUM_FAIL_NO_MV), and the open items. The draft went through
an external technical review (git reference corrected; verification
procedure separated from the maintainer pipeline; the 033 claim
narrowed to the documented fail-closed result; per-claim evidence
table; R2 defined as third-party reproducibility; doc count corrected
to 9) before publication.

## Fresh verification at the reference commit

After publication, the maintainer re-ran the documented procedure ON
the reference commit 02e7cea (2026-12-28 19:44 device time):

- python -m pytest -q : 907 passed + 13 subtests
- python tools/governance_audit.py : AUDIT_OK, findings: []

So the suite and audit results are now verified at the exact commit
the index cites (the published index predates this re-run and honestly
marked it "not yet re-run at 02e7cea"; this record supersedes that
line).

## Updated gate states

- R1: CLOSED (URL above)
- GAP #1 (L15 ownership): OPEN - deferred; deadline = end of the next
  working session, then the low-cost fallback (documented exception)
  via a gated queue step with maintainer approval
- Phase 101 (Proof-Carrying Receipts): still HELD - per the recorded
  decision it needs BOTH gates resolved plus a fresh explicit go; GAP
  #1 remains open, so 101 stays HELD even though R1 is now closed

Honesty: publication of the index does not itself validate any claim;
R2 (third-party reproducibility) is the arbiter and is now possible -
any reviewer can clone, inspect 02e7cea, run the two commands and
compare against this record. R2 remains open.
R138INNER
echo "$D_SHA  $F.new" | sha256sum -c - >/dev/null 2>&1 || { echo "038_CHECKSUM_FAIL_NO_MV"; rm -f "$F.new"; exit 1; }
mv "$F.new" "$F"
echo "038_APPLIED"
