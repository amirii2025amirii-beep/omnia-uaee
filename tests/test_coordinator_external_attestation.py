from __future__ import annotations

from omnia_dev_engine.trust_core_v1.external_attestation_gate import (
    evaluate_external_attestation,
)
from omnia_dev_engine.trust_core_v1.integration_coordinator import (
    TrustCoreV1Coordinator,
)
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.universal_data_model import (
    Action,
    Agent,
    Claim,
    Evidence,
    Source,
    Task,
)


def _make_gate(accepted: bool, ckpt: str, ev_sha: str) -> dict:
    return evaluate_external_attestation(
        runtime_mode="live_external" if accepted else "offline_mock",
        mission_id="m-coord-01",
        checkpoint_sha256=ckpt,
        raw_attestation={
            "attestor_id": "attestor-1",
            "mission_id": "m-coord-01",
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


def main() -> None:
    ckpt = "a" * 64
    ev_sha = "b" * 64
    ts = "2026-12-14T12:00:00Z"

    coord = TrustCoreV1Coordinator()
    coord.policy_engine.add_rule(
        PolicyRule(
            rule_id="R-COORD-ALLOW",
            action_type="inspect",
            risk_level="LOW",
            verdict="ALLOW",
            allowed_scopes=("mission:inspect",),
        )
    )

    agent = Agent(
        agent_id="ag-1",
        agent_name="Auditor",
        provider="local",
        model="test-model",
        model_version="1.0",
        created_at=ts,
    )
    task = Task(
        task_id="task-1",
        objective="Audit step",
        created_at=ts,
    )
    source = Source(
        source_id="src-1",
        source_type="MEMPOOL",
        locator="mempool://tx/1",
        acquired_at=ts,
        content_hash="c" * 64,
        status="OBSERVED",
    )
    claim = Claim(
        claim_id="clm-1",
        claim_text="Tx observed",
        task_id="task-1",
        agent_id="ag-1",
        created_at=ts,
        source_ids=("src-1",),
        status="UNKNOWN",
    )
    ev = Evidence(
        evidence_id="ev-1",
        evidence_type="TX_PROOF",
        content_hash=ev_sha,
        source_id="src-1",
        claim_id="clm-1",
        observed_at=ts,
        collected_at=ts,
        verification_status="UNVERIFIED",
    )

    act_denied = Action(
        action_id="act-denied-1",
        task_id="task-1",
        agent_id="ag-1",
        action_type="inspect",
        created_at=ts,
    )
    out_denied = coord.record_end_to_end_step(
        agent=agent,
        task=task,
        action=act_denied,
        source=source,
        claim=claim,
        ev=ev,
        chain_id="chain-denied",
        scope="mission:inspect",
        risk_level="LOW",
        receipt_id="rcpt-denied-1",
        recorded_at=ts,
        external_gate_verdict=_make_gate(False, ckpt, ev_sha),
        require_external_attestation=True,
    )
    assert out_denied["authorization"] == "DENIED"
    assert coord.auth_gate.can_execute("auth-act-denied-1") is False

    act_ok = Action(
        action_id="act-ok-1",
        task_id="task-1",
        agent_id="ag-1",
        action_type="inspect",
        created_at=ts,
    )
    out_ok = coord.record_end_to_end_step(
        agent=agent,
        task=task,
        action=act_ok,
        source=source,
        claim=claim,
        ev=ev,
        chain_id="chain-ok",
        scope="mission:inspect",
        risk_level="LOW",
        receipt_id="rcpt-ok-1",
        recorded_at=ts,
        external_gate_verdict=_make_gate(True, ckpt, ev_sha),
        require_external_attestation=True,
    )
    assert out_ok["authorization"] == "AUTHORIZED"
    assert coord.auth_gate.can_execute("auth-act-ok-1") is True

    print("OK: coordinator external attestation flow verified.")


if __name__ == "__main__":
    main()
