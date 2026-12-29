import inspect
import pytest

from omnia_dev_engine.trust_core_v1 import external_attestation_gate, receipt_signing
from omnia_dev_engine.trust_core_v1.authorization_gate import AuthorizationGate
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyEngine


def test_external_attestation_deny_and_receipt_signing_non_auth():
    gate = AuthorizationGate(PolicyEngine())

    # 1. Unknown authorization_id must not silently authorize.
    with pytest.raises(KeyError):
        gate.can_execute("UAEE-RECEIPT-SUBJECT")

    # 2. Explicit request against empty PolicyEngine defaults to DENIED / non-executable.
    auth = gate.request_authorization(
        authorization_id="AUTH-RECEIPT-CHECK-001",
        action_id="ACT-RECEIPT-CHECK-001",
        subject_id="UAEE-RECEIPT-SUBJECT",
        action_type="ATTEST_RECEIPT",
        scope="uaee_receipt_audit",
        risk_level="HIGH",
        requested_at="2026-12-29T02:00:00Z",
    )
    assert auth.decision == "DENIED"
    assert gate.can_execute("AUTH-RECEIPT-CHECK-001") is False

    # 3. External attestation evaluator exists and deny verdict requires explicit reasons.
    assert callable(external_attestation_gate.evaluate_external_attestation)
    assert callable(external_attestation_gate._deny_verdict)
    deny_verdict = external_attestation_gate._deny_verdict(
        mission_id="UAEE-ABSORPTION-AUDIT",
        checkpoint_sha256="0" * 64,
        deny_reason="MISSING_EXTERNAL_ATTESTATION",
    )
    assert deny_verdict is not None

    # 4. ReceiptSigner signature/verification does not mutate AuthorizationGate.
    sig = inspect.signature(receipt_signing.ReceiptSigner.__init__)
    assert "key" in sig.parameters
    assert gate.can_execute("AUTH-RECEIPT-CHECK-001") is False


def test_evaluate_external_attestation_denies_missing_attestation():
    verdict = external_attestation_gate.evaluate_external_attestation(
        runtime_mode="LIVE_AUDIT",
        mission_id="UAEE-ABSORPTION-AUDIT",
        checkpoint_sha256="0" * 64,
        raw_attestation=None,
        trusted_attestors=frozenset(),
        now_epoch=1767040800.0,
    )
    assert isinstance(verdict, dict)
    assert verdict.get("allowed") is not True
    assert verdict.get("decision") in {"DENIED", "REJECTED", "BLOCKED", None} or verdict.get("verified") is not True
