from __future__ import annotations

import copy
from pathlib import Path

from omnia_dev_engine.trust_core_v1.attestation_pipeline_v2 import (
    evaluate_hardened_attestation_contract,
)
from omnia_dev_engine.trust_core_v1.external_attestation_hardening import (
    sign_attestation_hmac_sha256,
)
from omnia_dev_engine.trust_core_v1.integration_coordinator import TrustCoreV1Coordinator
from omnia_dev_engine.trust_core_v1.runtime_state_and_mode import (
    RuntimeModeConfig,
    SqliteReplayGuard,
)
from omnia_dev_engine.trust_core_v1.universal_data_model import (
    Action,
    Agent,
    Claim,
    Evidence,
    Source,
    Task,
)


def run_verification(cache_dir: Path | None = None) -> dict[str, object]:
    ts = "2026-12-14T00:55:00Z"
    ckpt = "838bc41da452ec09bbc1b856ef9e69e9740e0d734fdb769a8216f6f4c130525d"
    secret = "independent-verifier-key-v1"

    # 1. Coordinator E2E step check
    coord = TrustCoreV1Coordinator()
    e2e = coord.record_end_to_end_step(
        agent=Agent(
            agent_id="ag-verify",
            agent_name="VerifyAgent",
            provider="local",
            model="mock-v1",
            model_version="1.0.0",
            created_at=ts,
        ),
        task=Task(task_id="tk-verify", objective="Verify end-to-end governance", created_at=ts),
        action=Action(
            action_id="act-verify",
            task_id="tk-verify",
            agent_id="ag-verify",
            action_type="READ_ONLY_CHECK",
            created_at=ts,
        ),
        source=Source(
            source_id="src-verify",
            source_type="EXECUTION_LOG",
            locator="mem://verify-log",
            acquired_at=ts,
            content_hash="1" * 64,
        ),
        claim=Claim(
            claim_id="clm-verify",
            claim_text="End-to-end flow preserves DEFAULT_DENY and verified=False",
            task_id="tk-verify",
            agent_id="ag-verify",
            created_at=ts,
            source_ids=("src-verify",),
            status="UNKNOWN",
        ),
        ev=Evidence(
            evidence_id="ev-verify",
            evidence_type="EXECUTION_TRACE",
            content_hash="2" * 64,
            source_id="src-verify",
            claim_id="clm-verify",
            observed_at=ts,
            collected_at=ts,
            verification_status="UNKNOWN",
        ),
        chain_id="chain-verify",
        scope="TRUST_CORE_V1",
        risk_level="LOW",
        receipt_id="rcpt-verify",
        recorded_at=ts,
    )
    coord.close()
    assert e2e["authorization"] == "DENIED"
    assert e2e["verified"] is False

    # 2. Hardened attestation + SQLite replay persistence
    base_dir = cache_dir or (Path.home() / ".cache")
    db_path = base_dir / "omnia_e2e_verify.sqlite3"
    if db_path.exists():
        db_path.unlink()

    rec = {
        "record_id": "att-e2e-001",
        "nonce": "nonce-e2e-001",
        "schema_version": "2.0.0",
        "created_at_utc": "2026-12-14T00:50:00Z",
        "expires_at_utc": "2026-12-14T01:50:00Z",
        "target_scope": "OMNIA_TRUST_CORE_V1_PHASES_0_28",
        "reference_checkpoint_sha256": ckpt,
        "verified": False,
        "attestor": {
            "independent_external_authority": True,
            "authority_name": "ExternalAuditAuthority",
            "signature_or_proof_ref": "proof://audit-e2e-001",
        },
        "non_self_referential_guarantees": {
            "self_attested": False,
            "model_consensus_used": False,
            "legacy_mutated": False,
        },
        "gate_attestations": [
            {"gate_id": "EXT-GATE-01", "status": "ATTESTED_EXTERNALLY", "evidence_ref": "ev://gate-01"},
            {"gate_id": "EXT-GATE-02", "status": "PENDING_EXTERNAL_ATTESTATION", "evidence_ref": "ev://gate-02"},
            {"gate_id": "EXT-GATE-03", "status": "PENDING_EXTERNAL_ATTESTATION", "evidence_ref": "ev://gate-03"},
            {"gate_id": "EXT-GATE-04", "status": "PENDING_EXTERNAL_ATTESTATION", "evidence_ref": "ev://gate-04"},
            {"gate_id": "EXT-GATE-05", "status": "PENDING_EXTERNAL_ATTESTATION", "evidence_ref": "ev://gate-05"},
        ],
    }
    rec["signature"] = sign_attestation_hmac_sha256(rec, secret)

    guard = SqliteReplayGuard(db_path)
    ok_res = evaluate_hardened_attestation_contract(
        rec,
        expected_checkpoint_sha256=ckpt,
        secret_key=secret,
        evaluated_at_utc=ts,
        replay_guard=guard,
    )
    assert ok_res["pipeline_accepted"] is True
    assert ok_res["verified"] is False

    tampered = copy.deepcopy(rec)
    tampered["record_id"] = "att-e2e-002"
    tampered["nonce"] = "nonce-e2e-002"
    tampered["gate_attestations"][2]["status"] = "ATTESTED_EXTERNALLY"
    bad_res = evaluate_hardened_attestation_contract(
        tampered,
        expected_checkpoint_sha256=ckpt,
        secret_key=secret,
        evaluated_at_utc=ts,
        replay_guard=guard,
    )
    assert bad_res["pipeline_accepted"] is False
    assert "INVALID_SIGNATURE" in bad_res["crypto_reasons"]

    guard.close()
    db_path.unlink(missing_ok=True)

    return {
        "status": "ALL_CHECKS_PASSED",
        "e2e_authorization": e2e["authorization"],
        "e2e_verified": e2e["verified"],
        "valid_attestation_accepted": ok_res["pipeline_accepted"],
        "tampered_attestation_rejected": not bad_res["pipeline_accepted"],
        "mode": RuntimeModeConfig(mode="offline_mock").describe(),
    }


if __name__ == "__main__":
    print(run_verification())
