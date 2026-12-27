#!/usr/bin/env bash
# 006 (self-contained): Phase 98 step 1 adoption (maintainer-approved) -
# fixed module + its test reach master (gate-compliant), and ROADMAP
# section 12 records the demo receipt. Constants embedded (94N-fix).
MOD_SHA="893b21d445bef0c8319cea7d4178edaaed690a7374fd7534159bcf3cc51c2e69"
TST_SHA="d1dae3f00d5cd96ec940d3f642c285300d19b00d2e4aa701a89dc49cd6a4cf52"
OLD_ROAD="80764cd10a7c1b05d10609b183aa4ae60863b315e9b6197f81d9b19da15819e2"
NEW_ROAD="857e861b1b2d2a78e27bc268c12c001954998e101c41867a135e17f39ed13007"
mkdir -p tools tests
if [ ! -f tools/demo_repair_target.py ]; then
cat > tools/demo_repair_target.py.new <<'M6INNER'
import hashlib


def stable_id(text):
    """Demo target (Phase 98): deterministic short id."""
    return "omnia-" + hashlib.sha256(text.encode()).hexdigest()[:12]
M6INNER
echo "$MOD_SHA  tools/demo_repair_target.py.new" | sha256sum -c - >/dev/null 2>&1 || { echo "006_MOD_FAIL_NO_MV"; rm -f tools/demo_repair_target.py.new; exit 1; }
mv tools/demo_repair_target.py.new tools/demo_repair_target.py
echo "006_MOD_OK"
else
echo "006_MOD_ALREADY_PRESENT"
fi
if [ ! -f tests/test_demo_repair_target.py ]; then
cat > tests/test_demo_repair_target.py.new <<'T6INNER'
import hashlib

from tools.demo_repair_target import stable_id


def test_stable_id_deterministic_hash():
    text = "omnia"
    want = "omnia-" + hashlib.sha256(text.encode()).hexdigest()[:12]
    assert stable_id(text) == want
T6INNER
echo "$TST_SHA  tests/test_demo_repair_target.py.new" | sha256sum -c - >/dev/null 2>&1 || { echo "006_TST_FAIL_NO_MV"; rm -f tests/test_demo_repair_target.py.new; exit 1; }
mv tests/test_demo_repair_target.py.new tests/test_demo_repair_target.py
echo "006_TST_OK"
else
echo "006_TST_ALREADY_PRESENT"
fi
F="docs/UAEE_ROADMAP_20261226.md"
if grep -q "## 12. Phase 98 step 1 complete" "$F"; then echo "006_ROAD_ALREADY_PRESENT"; exit 0; fi
echo "$OLD_ROAD  $F" | sha256sum -c - >/dev/null 2>&1 || { echo "006_ROAD_PRE_GATE_FAIL_STOP"; exit 1; }
cp "$F" "$F.new" || { echo "006_CP_FAIL"; exit 1; }
cat >> "$F.new" <<'R6INNER'


## 12. Phase 98 step 1 complete: repair agent demo receipt

First full assisted self-repair cycle executed on-device (2026-12-27):
injected failure + buggy target in an ISOLATED worktree only; proposed
patch 8612e68a (single logical line, tools/demo_repair_target.py only);
repair_loop.py ran DETECT -> ISOLATE -> PROPOSE -> TEST -> RECEIPT ->
HUMAN GATE: target test green, FULL suite green (871 passed, 13
subtests, 1:48), receipt repair_receipt_20261227-224912.json (0600,
~/uaee_inventory), verdict PROPOSED_PENDING_HUMAN_GATE; maintainer
reviewed diff + receipt and approved adoption. The fixed module and its
test reach master via this gate-compliant step. Honesty: assisted
scenario - the proposer is external, the human gate remains; this does
NOT claim autonomous self-repair, and R2 remains open.
R6INNER
echo "$NEW_ROAD  $F.new" | sha256sum -c - >/dev/null 2>&1 || { echo "006_ROAD_POST_GATE_FAIL_NO_MV"; rm -f "$F.new"; exit 1; }
mv "$F.new" "$F"
echo "006_ROAD_OK"
echo "006_APPLIED"
