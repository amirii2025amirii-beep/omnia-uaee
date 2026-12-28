#!/usr/bin/env bash
# 036 (self-contained): central Process Lessons ledger - first governed
# home for process lessons (006, 009 recorded here; 010 NEW: the
# sandbox is the verifier, not the only producer - device-side
# artifact creation proven by step 035 at 71be730; no retry loops
# against a failing signing service) plus the standing lesson that the
# fail-closed checksum gates are the real product (0dd3e5e incident).
# New doc, checksum-gated, fail-closed, idempotent. Constants embedded
# (94N-fix). FIX vs first attempt: single-brace groups (the draft used
# f-string-style double braces with a replace-based generator, which
# broke the gate line - caught in sandbox verify, never reached any
# device).
F="docs/OMNIA_PROCESS_LESSONS_20261228.md"
D_SHA="117102845b1fea23c68980e0d73c594977359b3912e043c1c74ca1bd92e76740"
if [ -f "$F" ]; then echo "036_ALREADY_PRESENT"; exit 0; fi
mkdir -p docs
cat > "$F.new" <<'PL36INNER'
# OMNIA Process Lessons - central ledger (2026-12-28)

STATUS: GOVERNED reference doc (queue step 036). Append-only: lessons
are added, never rewritten; a corrected lesson is a new numbered
lesson. This file consolidates process lessons that were previously
scattered across session context and commit messages, and records the
2026-12-28 signing-service lesson as Lesson 010.

## Lesson 006 - ROADMAP section headers are single-spaced

The ROADMAP gate and the auditor expect headers of the exact form
`## N. Title` (one space after the dot-terminated number). A
double-space variant fails the section-integrity check. Verified
twice (steps 017/024 era).

## Lesson 009 - queue-script sha covers the file plus its block

The D_SHA constant of a new-file queue step is
sha256(entire embedded document as it will land on disk), computed
without rstrip or trimming; the generator embeds the document and the
heredoc, and the round-trip regex must match the full block. Partial
hashes produce on-device CHECKSUM_FAIL.

## Lesson 010 - the sandbox is the verifier, not the only producer

Commit signing exists ONLY in the assistant sandbox
(vibe-commit-signing proxy); when it is down (HTTP 403), the
maintainer can create the verified artifact DEVICE-SIDE and push from
there - proven 2026-12-28 by queue step 035 (sha c3e37c07, created on
device, applied at 71be730, identical bytes to the sandbox-verified
version). Rules: (a) the checksum gate is the trust anchor, not the
producer's location; (b) an artifact is device-safe only after a full
sandbox verify cycle (apply, sha match, ALREADY_PRESENT, tamper
fail-closed, REGENERATION AFTER TAMPER verified, AUDIT_OK); (c) the
tamper test ends only with a VERIFIED regeneration of the constants
before any commit (the 0dd3e5e incident); (d) no retry loops against
a failing signing service - single attempts after long pauses; the
2026-12-28 pattern showed bursts correlate with repeated 403s and
that after full silence a single 403 means the service is down, not
rate-limited.

## Standing lesson - fail-closed gates are the real product

Twice on 2026-12-28 the on-device checksum gate rejected corrupted
upstream (033_CHECKSUM_FAIL_NO_MV against the 0dd3e5e scripts; no
file, no APPLIED entry, no commit). This is the strongest recorded
evidence for the Proof-Carrying claim and should be cited in R1/R2
material BEFORE phase 101 extends the receipt schema.
PL36INNER
echo "$D_SHA  $F.new" | sha256sum -c - >/dev/null 2>&1 || { echo "036_CHECKSUM_FAIL_NO_MV"; rm -f "$F.new"; exit 1; }
mv "$F.new" "$F"
echo "036_APPLIED"
