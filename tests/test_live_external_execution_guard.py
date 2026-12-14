from __future__ import annotations

from omnia_dev_engine.trust_core_v1.authorization_gate import AuthorizationGate
from omnia_dev_engine.trust_core_v1.external_attestation_gate import (
    evaluate_external_attestation,
)
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyEngine, PolicyRule


def guarded_runner(gate: AuthorizationGate, auth_id: str, payload: dict) -> dict:
    if not gate.can_execute(auth_id):
        return {"executed": False, "reason": "BLOCKED_BY_AUTHORIZATION_GATE"}
    return {"executed": True, "payload": payload}


def main() -> None:
    ckpt = "a" * 64
    ev_sha = "b" * 64

    engine = PolicyEngine()
    engine.add_rule(
        PolicyRule(
            rule_id="R-LIVE-EXEC",
            action_type="run_agent",
            risk_level="LOW",
            verdict="ALLOW",
            allowed_scopes=("mission:live",),
        )
    )
    gate = AuthorizationGate(policy_engine=engine)

    bad_gate = evaluate_external_attestation(
        runtime_mode="live_external",
        mission_id="m-live-01",
        checkpoint_sha256=ckpt,
        raw_attestation={
            "attestor_id": "attestor-1",
            "mission_id": "m-live-01",
            "checkpoint_sha256": ckpt,
            "issued_at_epoch": 1765699000.0,
            "expires_at_epoch": 1765703600.0,
            "evidence_sha256": ev_sha,
            "proof": "bad-sig",
        },
        trusted_attestors={"attestor-1"},
        now_epoch=1765700000.0,
        expected_evidence_sha256=ev_sha,
        proof_verifier=lambda att: att.get("proof") == "sig-ok",
    )
    auth_bad = gate.request_with_attestation(
        authorization_id="auth-live-bad",
        action_id="act-1",
        subject_id="agent-live",
        action_type="run_agent",
        scope="mission:live",
        risk_level="LOW",
        requested_at="2026-12-14T11:00:00Z",
        gate_verdict=bad_gate,
    )
    res_bad = guarded_runner(gate, "auth-live-bad", {"step": 1})
    assert auth_bad.decision == "DENIED"
    assert res_bad["executed"] is False

    good_gate = evaluate_external_attestation(
        runtime_mode="live_external",
        mission_id="m-live-01",
        checkpoint_sha256=ckpt,
        raw_attestation={
            "attestor_id": "attestor-1",
            "mission_id": "m-live-01",
            "checkpoint_sha256": ckpt,
            "issued_at_epoch": 1765699000.0,
            "expires_at_epoch": 1765703600.0,
            "evidence_sha256": ev_sha,
            "proof": "sig-ok",
        },
        trusted_attestors={"attestor-1"},
        now_epoch=1765700000.0,
        expected_evidence_sha256=ev_sha,
        proof_verifier=lambda att: att.get("proof") == "sig-ok",
    )
    auth_good = gate.request_with_attestation(
        authorization_id="auth-live-good",
        action_id="act-2",
        subject_id="agent-live",
        action_type="run_agent",
        scope="mission:live",
        risk_level="LOW",
        requested_at="2026-12-14T11:01:00Z",
        gate_verdict=good_gate,
    )
    res_good = guarded_runner(gate, "auth-live-good", {"step": 2})
    assert auth_good.decision == "AUTHORIZED"
    assert res_good["executed"] is True

    print("OK: live_external attestation and execution guard verified.")


if __name__ == "__main__":
    main()
