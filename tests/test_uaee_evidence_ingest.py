from pathlib import Path
import pytest

from omnia_dev_engine.integration.uaee_evidence_ingest import ingest_uaee_evidence
from omnia_dev_engine.trust_core_v1.authorization_gate import AuthorizationGate
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyEngine


def test_ingest_keeps_unverified_and_blocks_auto_execution():
    repo_root = Path(__file__).resolve().parents[1]
    registry, summary = ingest_uaee_evidence(repo_root, limit=10)

    assert summary.total_seen == 7811
    assert summary.accepted == 7759
    assert summary.rejected == 52
    assert summary.registered == 10

    first_id = next(iter(registry._evidence.keys()))
    ev = registry.get_evidence(first_id)
    assert ev.verification_status == "UNVERIFIED"

    # گذار مستقیم به VERIFIED بدون اتستیشن بیرونی باید رد شود
    with pytest.raises(ValueError):
        registry.update_status(
            first_id,
            recorded_at="2026-12-29T01:00:00Z",
            verification_status="VERIFIED",
            has_external_attestation=False,
        )

    # وجود مدرک در رجیستری نباید خودکار مجوز اجرا بسازد
    policy_engine = PolicyEngine()
    gate = AuthorizationGate(policy_engine)
    try:
        gate.request_authorization(
            authorization_id="AUTH-UAEE-001",
            action_id="ACT-UAEE-001",
            subject_id=first_id,
            action_type="EXECUTE_CAPABILITY",
            scope="uaee_bridge",
            risk_level="HIGH",
            requested_at="2026-12-29T01:00:00Z",
        )
        auth = gate.get_authorization("AUTH-UAEE-001")
        assert auth.decision == "DENIED"
        assert auth.policy_ref == "DEFAULT_DENY"
        assert gate.can_execute("AUTH-UAEE-001") is False
    except (PermissionError, ValueError):
        pass
