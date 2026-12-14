import unittest
from datetime import datetime, timezone

from omnia_dev_engine.trust_core_v1.authorization_gate import AuthorizationGate
from omnia_dev_engine.trust_core_v1.execution_broker import ExecutionBroker
from omnia_dev_engine.trust_core_v1.ledger_store import SQLiteLedger
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyEngine, PolicyRule
from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner

FIXED_TS = "2026-01-01T00:00:00+00:00"


def _broker(signer=None) -> ExecutionBroker:
    policy = PolicyEngine()
    policy.add_rule(PolicyRule(
        rule_id="ALLOW-DEMO", action_type="DEMO_ACTION", risk_level="LOW",
        verdict="ALLOW", allowed_scopes=(), description="allow demo actions",
    ))
    return ExecutionBroker(auth_gate=AuthorizationGate(policy_engine=policy), signer=signer)


def _denied(broker, auth_id):
    auth = broker.auth_gate.request_authorization(
        authorization_id=auth_id, action_id="a", subject_id="agent-1",
        action_type="UNKNOWN_ACTION", scope="demo", risk_level="LOW",
        requested_at=FIXED_TS,
    )
    return broker.execute(
        execution_id="exec-" + auth_id, authorization_id=auth.authorization_id,
        executor_kind="SIMULATED", arguments={"x": 1}, requested_at=FIXED_TS,
    )


class TestSQLiteLedger(unittest.TestCase):
    def test_append_and_reload_roundtrip(self):
        ledger = SQLiteLedger()
        broker = _broker(signer=ReceiptSigner(key=b"x"))
        rec = _denied(broker, "auth-l1")
        ledger.append_receipt(rec)
        loaded = ledger.load_receipts()
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0].receipt_hash, rec.receipt_hash)
        self.assertEqual(loaded[0].signature, rec.signature)
        self.assertTrue(ledger.verify_chain())
        self.assertTrue(ledger.verify_signatures(ReceiptSigner(key=b"x")))
        ledger.close()

    def test_persists_across_connections(self):
        import tempfile, os
        fd, path = tempfile.mkstemp(suffix=".sqlite3")
        os.close(fd)
        try:
            ledger = SQLiteLedger(path)
            broker = _broker()
            ledger.append_receipt(_denied(broker, "auth-l2"))
            ledger.close()

            ledger2 = SQLiteLedger(path)
            self.assertEqual(len(ledger2.load_receipts()), 1)
            self.assertTrue(ledger2.verify_chain())
            ledger2.close()
        finally:
            os.unlink(path)

    def test_rejects_out_of_chain_append(self):
        ledger = SQLiteLedger()
        broker = _broker()
        rec = _denied(broker, "auth-l3")
        bad = type(rec)(
            execution_id="exec-x", authorization_id=rec.authorization_id,
            executor_kind="SIMULATED", status="BLOCKED_BY_GATE",
            requested_at=FIXED_TS, input_digest=rec.input_digest,
            error_note="x", prev_receipt_hash="not-the-tail",
        )
        with self.assertRaises(ValueError):
            ledger.append_receipt(bad)
        self.assertEqual(ledger.tail_receipt_hash(), "")
        ledger.close()

    def test_detects_direct_db_tampering(self):
        ledger = SQLiteLedger()
        broker = _broker()
        ledger.append_receipt(_denied(broker, "auth-l4"))
        ledger._conn.execute(
            "UPDATE receipts SET error_note = 'TAMPERED' WHERE execution_id = ?",
            ("exec-auth-l4",),
        )
        ledger._conn.commit()
        with self.assertRaises(ValueError):
            ledger.load_receipts()
        ledger.close()


if __name__ == "__main__":
    unittest.main()
