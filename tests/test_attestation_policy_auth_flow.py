from __future__ import annotations

from omnia_dev_engine.trust_core_v1.authorization_gate import AuthorizationGate
from omnia_dev_engine.trust_core_v1.external_attestation_gate import (
    evaluate_external_attestation,
)
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyEngine, PolicyRule


def build_gate_verdict(*, accepted: bool, attestor_id: str = "attestor-1") -> dict:
    ckpt = "a" * 64
    return evaluate_external_attestation(
        runtime_mode="live_external" if accepted else "offline_mock",
        mission_id="m-demo-01",
        checkpoint_sha256=ckpt,
        raw_attestation={
            "attestor_id": attestor_id,
            "mission_id": "m-demo-01",
            "checkpoint_sha256": ckpt,
            "issued_at_epoch": 1765699000.0,
            "expires_at_epoch": 1765703600.0,
            "evidence_sha256": "b" * 64,
            "proof": "sig-ok",
        },
        trusted_attestors={"attestor-1"},
        now_epoch=1765700000.0,
        expected_evidence_sha256="b" * 64,
        proof_verifier=lambda att: att.get("proof") == "sig-ok",
    )


def main() -> None:
    engine = PolicyEngine()
    engine.add_rule(
        PolicyRule(
            rule_id="R-ALLOW-READ",
            action_type="inspect",
            risk_level="LOW",
            verdict="ALLOW",
            allowed_scopes=("mission:read",),
        )
    )
    engine.add_rule(
        PolicyRule(
            rule_id="R-REVIEW-EXEC",
            action_type="execute",
            risk_level="MEDIUM",
            verdict="REVIEW",
            requires_human_approval=True,
            allowed_scopes=("mission:exec",),
        )
    )
    gate = AuthorizationGate(policy_engine=engine)

    # 1. Gate rejected -> DENIED even if policy rule is ALLOW
    denied_gate = build_gate_verdict(accepted=False)
    auth_denied = gate.request_with_attestation(
        authorization_id="auth-1",
        action_id="act-1",
        subject_id="agent-a",
        action_type="inspect",
        scope="mission:read",
        risk_level="LOW",
        requested_at="2026-12-14T10:00:00Z",
        gate_verdict=denied_gate,
    )
    assert auth_denied.decision == "DENIED"
    assert gate.can_execute("auth-1") is False

    # 2. Gate accepted + REVIEW policy -> PENDING_APPROVAL until approved
    ok_gate = build_gate_verdict(accepted=True)
    auth_pending = gate.request_with_attestation(
        authorization_id="auth-2",
        action_id="act-2",
        subject_id="agent-a",
        action_type="execute",
        scope="mission:exec",
        risk_level="MEDIUM",
        requested_at="2026-12-14T10:01:00Z",
        gate_verdict=ok_gate,
    )
    assert auth_pending.decision == "PENDING_APPROVAL"
    assert gate.can_execute("auth-2") is False

    approved = gate.approve_pending(
        authorization_id="auth-2",
        approver_id="reviewer-1",
        approved_at="2026-12-14T10:02:00Z",
    )
    assert approved.decision == "AUTHORIZED"
    assert gate.can_execute("auth-2") is True

    # 3. Gate accepted + ALLOW policy -> AUTHORIZED immediately
    auth_ok = gate.request_with_attestation(
        authorization_id="auth-3",
        action_id="act-3",
        subject_id="agent-a",
        action_type="inspect",
        scope="mission:read",
        risk_level="LOW",
        requested_at="2026-12-14T10:03:00Z",
        gate_verdict=ok_gate,
    )
    assert auth_ok.decision == "AUTHORIZED"
    assert gate.can_execute("auth-3") is True

    print("OK: attestation + policy + authorization flow verified.")


if __name__ == "__main__":
    main()
