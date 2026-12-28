#!/usr/bin/env bash
# 039 (self-contained): LIVE DEMO of the Intent Ledger (phase 100) - the
# maintainer-approved next action after R1 closure (038), performed with
# NO engine change. Ships tools/run_intent_demo.py which, when run on
# the device, records ONE real human-gated intent in ~/.omnia/GOALS.json
# (0600) using the EXISTING module omnia_dev_engine/trust_core_v1/
# intent_ledger.py exactly as device-verified at 1b37f0c:
#   PROPOSE (source=system) -> APPROVE (approved_by=human-amir)
# and then STOPS at APPROVED on purpose (DELEGATE is recorded only when
# real execution starts). Covers the five demo conditions: real
# recording (device ReceiptSigner key), independent approver (the module
# itself rejects system->system), policy-conformant delegation (not
# performed), verifiable chain (verify() fail-closed), and honest status
# (APPROVED, nothing more). The demo is idempotent (same statement
# digest is never re-proposed) and fail-closed (IntentLedgerError exits
# non-zero). Demo-side note recorded honestly: the intents() projection
# drops statement_digest after the first transition (latest-entry
# projection), so the demo scans full entries() for idempotency; any
# fix to that projection is gated future work, NOT part of this step.
# Checksum-gated (sha256 of the demo file as it lands), fail-closed,
# idempotent. Constants embedded (94N-fix).
F="tools/run_intent_demo.py"
D_SHA="475379c30645b75c7d59b412a3653e40112a8185ff92bdddce566104f488585b"
if [ -f "$F" ]; then echo "039_ALREADY_PRESENT"; exit 0; fi
mkdir -p tools
cat > "$F.new" <<'D39INNER'
#!/usr/bin/env python3
"""OMNIA queue step 039 - LIVE Intent Ledger demo (no engine change).

Records ONE real, human-gated intent in the device ledger
(~/.omnia/GOALS.json, 0600 enforced) using the EXISTING phase-100
module (omnia_dev_engine/trust_core_v1/intent_ledger.py) exactly as
shipped and device-verified at commit 1b37f0c:

    PROPOSE (source=system)  ->  APPROVE (approved_by=human-amir)

and then intentionally STOPS at APPROVED: DELEGATE is recorded only
when real execution actually starts. This demonstrates the five demo
conditions from the maintainer review (2026-12-28):

  1. the goal is REALLY recorded (statement + statement_digest on disk,
     signed by the device ReceiptSigner key);
  2. the approver is INDEPENDENT of the proposer: the system author
     proposes, the human approves - the module itself rejects any
     system->system transition (INTENT_SELF_TRANSITION_FAIL);
  3. delegation stays policy-conformant: it is NOT performed here;
  4. the receipt chain is verifiable: verify() recomputes the chain,
     every digest and every signature, fail-closed;
  5. recorded status matches the claimed status: APPROVED - and the
     honest note below says exactly that, nothing more.

Idempotent: if an intent with the same statement_digest already exists
in the ledger, it is NOT re-proposed; the current state is reported.
Fail-closed: any IntentLedgerError is printed with its code and the
process exits non-zero. Additive: no existing module is modified.
"""

import hashlib
import json
import stat
import sys
from pathlib import Path

# Self-contained import bootstrap: this script lives in tools/ and is run
# as `python tools/run_intent_demo.py` from the repo root, so the repo
# root is NOT on sys.path by default. Add it (additive; no engine change).
_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from omnia_dev_engine.trust_core_v1.intent_ledger import (
    IntentLedger,
    IntentLedgerError,
)
from omnia_dev_engine.trust_core_v1.universal_data_model import (
    canonical_digest,
)

STATEMENT = (
    "Close OWNERLESS GAP #1 (L15 ownership in the 35-supersystem "
    "taxonomy) via the external reconciliation review output, or - if "
    "the review does not arrive by the agreed deadline - a documented "
    "exception recorded as a gated queue step."
)
PROPOSER = "system"
APPROVER = "human-amir"


def main() -> int:
    ledger = IntentLedger()  # default ~/.omnia/GOALS.json + device key
    digest = canonical_digest({"statement": STATEMENT})
    # Scan the FULL entry list (not the intents() projection): after the
    # first transition the latest entry per intent no longer carries
    # statement_digest, so intents() alone cannot detect an existing
    # proposal. entries() sees every signed entry, PROPOSE included.
    existing = [e for e in ledger.entries()
                if e.get("statement_digest") == digest]
    if existing:
        iid = existing[0]["intent_id"]
        print("INTENT_ALREADY_PRESENT:" + iid)
    else:
        proposed = ledger.propose(
            STATEMENT, source=PROPOSER,
            metadata={
                "origin": "queue-step-039-intent-demo",
                "gate_ref":
                    "docs/OMNIA_GAP1_AND_PHASE100_GATES_DECISION_20261228.md",
            })
        iid = proposed["intent_id"]
        print("INTENT_PROPOSED:" + iid + ":by=" + proposed["author"])
        approved = ledger.approve(
            iid, APPROVER,
            note=("Maintainer human gate (queue step 039 demo); "
                  "approver independent of the system proposer."))
        print("INTENT_APPROVED_BY:" + approved["actor"])
    cur = ledger.current(iid)
    v = ledger.verify()
    path = ledger.path
    mode = stat.S_IMODE(path.stat().st_mode)
    print("INTENT_ID:" + iid)
    print("STATUS:" + cur["status"])
    print("HUMAN_GATE:" + json.dumps(cur.get("human_gate"), sort_keys=True))
    print("STATEMENT_DIGEST:" + digest)
    print("ENTRIES:" + str(v["entries"]))
    print("VERDICT:" + v["verdict"])
    print("LEDGER_PATH:" + str(path))
    print("LEDGER_MODE:%o" % mode)
    print("LEDGER_SHA256:" + hashlib.sha256(path.read_bytes()).hexdigest())
    print("NOTE: status intentionally stays APPROVED; DELEGATE is "
          "recorded only when real execution of this intent starts "
          "(no engine change; queue step 039 demo).")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except IntentLedgerError as exc:
        print("INTENT_LEDGER_FAIL_CLOSED:" + str(exc))
        sys.exit(1)
D39INNER
echo "$D_SHA  $F.new" | sha256sum -c - >/dev/null 2>&1 || { echo "039_CHECKSUM_FAIL_NO_MV"; rm -f "$F.new"; exit 1; }
mv "$F.new" "$F"
echo "039_DEMO_SHIPPED"
echo "039_APPLIED"
