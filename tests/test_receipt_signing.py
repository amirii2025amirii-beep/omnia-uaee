import unittest
from datetime import datetime, timezone

from omnia_dev_engine.trust_core_v1.authorization_gate import AuthorizationGate
from omnia_dev_engine.trust_core_v1.execution_broker import ExecutionBroker
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyEngine, PolicyRule
from omnia_dev_engine.trust_core_v1.receipt_signing import HAVE_ED25519, ReceiptSigner


def _ts() -> str:
    return datetime.now(timezone.utc).isoformat()


def _broker(signer=None) -> ExecutionBroker:
    policy = PolicyEngine()
    policy.add_rule(PolicyRule(
        rule_id="ALLOW-DEMO", action_type="DEMO_ACTION", risk_level="LOW",
        verdict="ALLOW", allowed_scopes=(), description="allow demo actions",
    ))
    return ExecutionBroker(auth_gate=AuthorizationGate(policy_engine=policy), signer=signer)


def _denied(broker, auth_id):
    ts = "2026-01-01T00:00:00+00:00"
    auth = broker.auth_gate.request_authorization(
        authorization_id=auth_id, action_id="a", subject_id="agent-1",
        action_type="UNKNOWN_ACTION", scope="demo", risk_level="LOW",
        requested_at=ts,
    )
    return broker.execute(
        execution_id="exec-" + auth_id, authorization_id=auth.authorization_id,
        executor_kind="SIMULATED", arguments={"x": 1}, requested_at=ts,
    )


class TestReceiptSigning(unittest.TestCase):
    def test_sign_and_verify_roundtrip(self):
        signer = ReceiptSigner(key=b"x")
        alg, sig = signer.sign("deadbeef")
        self.assertEqual(signer.alg,
                         "ED25519" if (HAVE_ED25519 and len(signer._key) == 32)
                         else "HMAC_SHA256")
        self.assertTrue(signer.verify("deadbeef", alg, sig))

    def test_32byte_key_uses_ed25519_when_available(self):
        """94E-fix: with a 32-byte key the signer must select
        Ed25519 when available (94D contract), else HMAC."""
        signer = ReceiptSigner(key=b"K" * 32)
        if HAVE_ED25519:
            self.assertEqual(signer.alg, "ED25519")
        else:
            self.assertEqual(signer.alg, "HMAC_SHA256")
        alg, sig = signer.sign("deadbeef")
        self.assertTrue(signer.verify("deadbeef", alg, sig))

    def test_tampered_message_fails(self):
        signer = ReceiptSigner(key=b"x")
        alg, sig = signer.sign("deadbeef")
        self.assertFalse(signer.verify("deadbeee", alg, sig))
        self.assertFalse(signer.verify("deadbeef", alg, "00" + sig[2:]))

    def test_broker_attaches_valid_signature(self):
        broker = _broker(signer=ReceiptSigner(key=b"x"))
        rec = _denied(broker, "auth-s1")
        self.assertEqual(rec.status, "BLOCKED_BY_GATE")
        self.assertTrue(rec.signature)
        self.assertTrue(broker.signature_valid(rec))

    def test_signature_not_part_of_receipt_hash(self):
        b1 = _broker()
        b2 = _broker(signer=ReceiptSigner(key=b"x"))
        rec1 = _denied(b1, "auth-s2")
        rec2 = _denied(b2, "auth-s2")
        self.assertEqual(rec1.receipt_hash, rec2.receipt_hash)
        self.assertTrue(b2.signature_valid(rec2))
        self.assertFalse(b1.signature_valid(rec1))


if __name__ == "__main__":
    unittest.main()
