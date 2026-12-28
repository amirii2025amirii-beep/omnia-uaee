#!/usr/bin/env bash
# 046 (self-contained): resolve the LIVE-vs-NOT-STARTED contradiction in
# doc 6 (OMNIA_SEVEN_DOMAINS_35_SUPERSYSTEMS_20261228.md section 5).
# Gated, minimal, in-place amendment (checksum old->new) of ONE sentence:
# "All others: NOT STARTED." gains the ONE documented exception (supersystem
# 23 Universal Execution Fabric = LIVE, matrix row L6, ratified by maintainer
# decision 040). Resolves the UNRESOLVED finding recorded in
# docs/OMNIA_L15_OWNERSHIP_DECISION_20261228.md section 4. NO other doc,
# NO code, NO test change. Fail-closed, idempotent. Constants embedded (94N-fix).
F="docs/OMNIA_SEVEN_DOMAINS_35_SUPERSYSTEMS_20261228.md"
F_OLD="74f56ad9d4ba3b3c56310a76f8ca13535980b4940ab7d42e9cd4749a8a0d669b"
F_NEW="1ff874c284d579f95bb05a57a74cf46ebb44ddf8a0dd03ac55e9b3c2269cb5cd"
if grep -q "ONE documented exception: 23 Universal" "$F"; then echo "046_ALREADY_PRESENT"; exit 0; fi
if [ ! -f "$F" ]; then echo "046_DOC_MISSING_FAIL_STOP"; exit 1; fi
echo "$F_OLD  $F" | sha256sum -c - >/dev/null 2>&1 || { echo "046_DOC_PRE_GATE_FAIL_STOP"; exit 1; }
python3 - "$F" <<'P46FIX'
import sys
p = sys.argv[1]
src = open(p).read()
old = "All others: NOT STARTED."
new = ("All others: NOT STARTED, with ONE documented exception: 23 Universal "
       "Execution Fabric is LIVE per the Architecture Reconciliation Matrix "
       "(row L6), ratified by the maintainer decision in "
       "docs/OMNIA_L15_OWNERSHIP_DECISION_20261228.md (2026-12-28, queue step "
       "040). This amendment resolves the LIVE-vs-NOT-STARTED tension recorded "
       "there as UNRESOLVED.")
assert src.count(old) == 1
open(p + ".new", "w").write(src.replace(old, new, 1))
P46FIX
echo "$F_NEW  $F.new" | sha256sum -c - >/dev/null 2>&1 || { echo "046_DOC_POST_GATE_FAIL_NO_MV"; rm -f "$F.new"; exit 1; }
mv "$F.new" "$F"
echo "046_DOC_OK"
echo "046_APPLIED"
