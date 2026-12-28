"""Behavioral tests for the Phase 100 Intent Ledger (gated GOALS.json)."""
import json, os, stat, unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from omnia_dev_engine.trust_core_v1.intent_ledger import (
    IntentLedger, IntentLedgerError, INTENT_LEDGER_VERSION,
    STATUS_PROPOSED, STATUS_APPROVED, STATUS_DELEGATED, STATUS_ACHIEVED,
    STATUS_REJECTED, STATUS_REVOKED,
)
from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner


def _make(tmp: Path) -> IntentLedger:
    return IntentLedger(path=tmp / "GOALS.json",
                        signer=ReceiptSigner(key=os.urandom(32)))


class TestIntentLedger(unittest.TestCase):
    def test_propose_and_happy_path_to_achieved(self):
        with TemporaryDirectory() as td:
            led = _make(Path(td))
            e = led.propose("build the demo", source="system")
            self.assertEqual(e["status"], STATUS_PROPOSED)
            self.assertEqual(e["human_gate"]["approved_by"], None)
            iid = e["intent_id"]
            led.approve(iid, approved_by="human-amir")
            led.delegate(iid, task_ref="task-42", delegated_by="human-amir")
            fin = led.mark(iid, STATUS_ACHIEVED, actor="human-amir")
            self.assertEqual(fin["status"], STATUS_ACHIEVED)
            self.assertEqual(fin["human_gate"]["approved_by"], "human-amir")
            self.assertEqual(led.verify()["verdict"], "INTENT_LEDGER_OK")

    def test_system_cannot_self_approve(self):
        with TemporaryDirectory() as td:
            led = _make(Path(td))
            iid = led.propose("autonomous goal", source="system")["intent_id"]
            with self.assertRaises(IntentLedgerError) as ctx:
                led.approve(iid, approved_by="system")
            self.assertIn("INTENT_SELF_TRANSITION_FAIL", str(ctx.exception))

    def test_bad_transitions_fail_closed(self):
        with TemporaryDirectory() as td:
            led = _make(Path(td))
            iid = led.propose("x", source="human-amir")["intent_id"]
            with self.assertRaises(IntentLedgerError) as ctx:
                led.delegate(iid, task_ref="t", delegated_by="human-amir")
            self.assertIn("INTENT_BAD_TRANSITION", str(ctx.exception))
            led.approve(iid, approved_by="human-amir")
            with self.assertRaises(IntentLedgerError):
                led.mark(iid, STATUS_ACHIEVED, actor="human-amir")
            with self.assertRaises(IntentLedgerError):
                led.mark(iid, "APPROVED", actor="human-amir")

    def test_empty_actor_and_unknown_intent_fail(self):
        with TemporaryDirectory() as td:
            led = _make(Path(td))
            iid = led.propose("y", source="human-amir")["intent_id"]
            with self.assertRaises(IntentLedgerError):
                led.approve(iid, approved_by="  ")
            with self.assertRaises(IntentLedgerError) as ctx:
                led.approve("intent-doesnotexist", approved_by="human")
            self.assertIn("INTENT_UNKNOWN", str(ctx.exception))

    def test_persistence_0600_reload_and_verify(self):
        with TemporaryDirectory() as td:
            tdp = Path(td)
            led = _make(tdp)
            iid = led.propose("durable goal", source="human-amir")["intent_id"]
            self.assertEqual(
                stat.S_IMODE((tdp / "GOALS.json").stat().st_mode), 0o600)
            led2 = IntentLedger(path=tdp / "GOALS.json", signer=led.signer)
            self.assertEqual(led2.current(iid)["status"], STATUS_PROPOSED)
            self.assertEqual(led2.verify()["entries"], 1)
            raw = json.loads((tdp / "GOALS.json").read_text())
            self.assertEqual(raw["version"], INTENT_LEDGER_VERSION)

    def test_tamper_detection_fail_closed(self):
        with TemporaryDirectory() as td:
            tdp = Path(td)
            led = _make(tdp)
            led.propose("tamper me", source="human-amir")
            p = tdp / "GOALS.json"
            data = json.loads(p.read_text())
            data["entries"][0]["statement"] = "forged"
            p.write_text(json.dumps(data))
            with self.assertRaises(IntentLedgerError) as ctx:
                IntentLedger(path=p, signer=led.signer)
            self.assertIn("INTENT_DIGEST_MISMATCH", str(ctx.exception))

    def test_bad_mode_fails_closed(self):
        with TemporaryDirectory() as td:
            tdp = Path(td)
            led = _make(tdp)
            led.propose("mode check", source="human-amir")
            p = tdp / "GOALS.json"
            p.chmod(0o644)
            with self.assertRaises(IntentLedgerError) as ctx:
                IntentLedger(path=p, signer=led.signer)
            self.assertIn("LEDGER_FILE_BAD_MODE", str(ctx.exception))

    def test_reject_and_revoke_terminal(self):
        with TemporaryDirectory() as td:
            led = _make(Path(td))
            iid = led.propose("rejected idea",
                              source="human-amir")["intent_id"]
            led.mark(iid, STATUS_REJECTED, actor="human-amir",
                     note="out of scope")
            self.assertEqual(led.current(iid)["status"], STATUS_REJECTED)
            with self.assertRaises(IntentLedgerError) as ctx:
                led.approve(iid, approved_by="human-amir")
            self.assertIn("INTENT_TERMINAL", str(ctx.exception))
            iid2 = led.propose("revoked idea",
                               source="human-amir")["intent_id"]
            led.approve(iid2, approved_by="human-amir")
            led.revoke(iid2, actor="human-amir", note="changed mind")
            self.assertEqual(led.current(iid2)["status"], STATUS_REVOKED)
            self.assertEqual(len(led.intents()), 2)


if __name__ == "__main__":
    unittest.main()
