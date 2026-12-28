from __future__ import annotations

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from omnia_dev_engine.trust_core_v1.intent_ledger import (
    IntentLedger,
    STATUS_APPROVED,
    STATUS_PROPOSED,
)
from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner
from omnia_dev_engine.trust_core_v1.universal_data_model import canonical_digest


def _make(tmp: Path) -> IntentLedger:
    return IntentLedger(path=tmp / "GOALS.json",
                        signer=ReceiptSigner(key=os.urandom(32)))


class IntentProjectionFixTests(unittest.TestCase):
    """Queue step 047 - the intents() projection keeps PROPOSE-entry fields."""

    def test_author_and_digest_survive_transition(self) -> None:
        with TemporaryDirectory() as td:
            led = _make(Path(td))
            iid = led.propose("fix the projection",
                              source="system")["intent_id"]
            led.approve(iid, approved_by="human-amir")
            proj = {p["intent_id"]: p for p in led.intents()}[iid]
            self.assertEqual(proj["status"], STATUS_APPROVED)
            self.assertEqual(proj["author"], "system")
            self.assertEqual(
                proj["statement_digest"],
                canonical_digest({"statement": "fix the projection"}),
            )

    def test_projection_detects_existing_intent_like_demo(self) -> None:
        with TemporaryDirectory() as td:
            led = _make(Path(td))
            led.propose("idempotent statement", source="system")
            led.approve(led.intents()[0]["intent_id"],
                        approved_by="human-amir")
            digests = {p["statement_digest"] for p in led.intents()
                       if p["statement_digest"]}
            want = canonical_digest({"statement": "idempotent statement"})
            self.assertIn(want, digests)
            # a second identical propose is now detectable from the
            # projection alone (the demo no longer NEEDS entries() for this)
            self.assertEqual(len(led.intents()), 1)

    def test_no_transition_projection_unchanged(self) -> None:
        with TemporaryDirectory() as td:
            led = _make(Path(td))
            led.propose("plain proposal", source="human-amir")
            proj = led.intents()[0]
            self.assertEqual(proj["status"], STATUS_PROPOSED)
            self.assertEqual(proj["author"], "human-amir")
            self.assertEqual(
                proj["statement_digest"],
                canonical_digest({"statement": "plain proposal"}),
            )

    def test_verify_still_ok_after_projection(self) -> None:
        with TemporaryDirectory() as td:
            led = _make(Path(td))
            iid = led.propose("chain check", source="system")["intent_id"]
            led.approve(iid, approved_by="human-amir")
            self.assertEqual(led.verify()["verdict"], "INTENT_LEDGER_OK")
            self.assertEqual(len(led.intents()), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
