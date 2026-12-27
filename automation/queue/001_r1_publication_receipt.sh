#!/usr/bin/env bash
# 001: record R1 forum-publication receipt in ROADMAP (append-only, checksum-guarded)
PRE_SHA="e05d522c86f9ecf36dbabb7227ccec87621a7d485dab0ddbc7978d901d0dcc08"
NEW_SHA="80764cd10a7c1b05d10609b183aa4ae60863b315e9b6197f81d9b19da15819e2"
F="docs/UAEE_ROADMAP_20261226.md"
grep -q "## 11. R1 publication receipt" "$F" && { echo "001_ALREADY_PRESENT"; exit 0; }
echo "$PRE_SHA  $F" | sha256sum -c - >/dev/null 2>&1 || { echo "001_PRE_GATE_FAIL_STOP"; exit 1; }
cp "$F" "$F.new" || { echo "001_CP_FAIL_STOP"; exit 1; }
cat >> "$F.new" <<'BLOCK_EOF'


## 11. R1 publication receipt (forum post)

The Category U falsification claim was published publicly by the
maintainer on 2026-12-27: reddit r/LocalLLM, post 1yuzm8m
(https://www.reddit.com/r/LocalLLM/comments/1yuzm8m/claim_for_public_falsification_category_u/).
Content: claim (a)+(b)+(c), zero full / two partial members, explicit
study limits, four falsification routes, symmetry clause, repo link.
Honesty: this is a publication receipt, NOT independent validation;
the R2 independent-attestation gate remains open. Venue recorded as
posted (r/LocalLLM, not r/LocalLLaMA).
BLOCK_EOF
echo "$NEW_SHA  $F.new" | sha256sum -c - >/dev/null 2>&1 || { echo "001_POST_GATE_FAIL_NO_MV"; rm -f "$F.new"; exit 1; }
mv "$F.new" "$F"
echo "001_APPLIED"
