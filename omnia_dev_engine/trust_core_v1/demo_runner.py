from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from omnia_dev_engine.trust_core_v1.attestation_pipeline_v2 import (
    evaluate_hardened_attestation_contract,
)
from omnia_dev_engine.trust_core_v1.collective_audit_bridge import (
    run_collective_governed_step,
)
from omnia_dev_engine.trust_core_v1.collective_orchestration import (
    ComputeTarget,
    PersistentCollectiveMemory,
)
from omnia_dev_engine.trust_core_v1.external_attestation_hardening import (
    sign_attestation_hmac_sha256,
)
from omnia_dev_engine.trust_core_v1.runtime_state_and_mode import (
    RuntimeModeConfig,
    SqliteReplayGuard,
)


def run_demo(output_path: Path | None = None) -> dict[str, Any]:
    ts = "2026-12-14T01:00:00Z"
    ckpt = "838bc41da452ec09bbc1b856ef9e69e9740e0d734fdb769a8216f6f4c130525d"
    secret = "independent-verifier-key-v1"

    cache_root = Path.home() / ".cache"
    replay_db = cache_root / "omnia_demo_replay.sqlite3"
    memory_db = cache_root / "omnia_demo_collective_memory.sqlite3"
    report_file = output_path or (cache_root / "omnia_demo_report.json")

    for p in (replay_db, memory_db):
        if p.exists():
            p.unlink()

    base_record = {
        "record_id": "att-demo-001",
        "nonce": "nonce-demo-001",
        "schema_version": "2.0.0",
        "created_at_utc": "2026-12-14T00:55:00Z",
        "expires_at_utc": "2026-12-14T02:00:00Z",
        "target_scope": "OMNIA_TRUST_CORE_V1_COLLECTIVE",
        "reference_checkpoint_sha256": ckpt,
        "verified": False,
        "attestor": {
            "independent_external_authority": True,
            "authority_name": "ExternalAuditAuthority",
            "signature_or_proof_ref": "proof://audit-demo-001",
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
    base_record["signature"] = sign_attestation_hmac_sha256(base_record, secret)

    replay_guard = SqliteReplayGuard(replay_db)
    valid_eval = evaluate_hardened_attestation_contract(
        base_record,
        expected_checkpoint_sha256=ckpt,
        secret_key=secret,
        evaluated_at_utc=ts,
        replay_guard=replay_guard,
    )
    replay_eval = evaluate_hardened_attestation_contract(
        base_record,
        expected_checkpoint_sha256=ckpt,
        secret_key=secret,
        evaluated_at_utc=ts,
        replay_guard=replay_guard,
    )

    tampered_record = copy.deepcopy(base_record)
    tampered_record["record_id"] = "att-demo-002"
    tampered_record["nonce"] = "nonce-demo-002"
    tampered_record["gate_attestations"][1]["status"] = "ATTESTED_EXTERNALLY"
    tampered_eval = evaluate_hardened_attestation_contract(
        tampered_record,
        expected_checkpoint_sha256=ckpt,
        secret_key=secret,
        evaluated_at_utc=ts,
        replay_guard=replay_guard,
    )

    mode_cfg = RuntimeModeConfig(mode="offline_mock")
    collective_mem = PersistentCollectiveMemory(memory_db)
    bundle = run_collective_governed_step(
        mission_id="demo-mission-01",
        objective="Demonstrate trust-native multi-agent orchestration and audit sealing",
        topic="trust-native-execution",
        subtasks=[
            {"subtask_id": "sub-1", "agent_id": "planner-agent", "risk_level": "LOW"},
            {"subtask_id": "sub-2", "agent_id": "critic-agent", "risk_level": "MEDIUM"},
        ],
        contributions=[
            {"agent_id": "planner-agent", "assertion": "Candidate plan v1", "origin_id": "src-shared-1"},
            {"agent_id": "critic-agent", "assertion": "Candidate plan v1", "origin_id": "src-shared-1"},
            {"agent_id": "verifier-agent", "assertion": "Needs external attestation", "origin_id": "src-indep-1"},
        ],
        compute_targets=[
            ComputeTarget(target_id="termux-local", backend_kind="termux_local", supports_live_external=False),
        ],
        mode_config=mode_cfg,
        collective_memory=collective_mem,
        attestation_evaluation=valid_eval,
        checkpoint_sha256=ckpt,
        recorded_at=ts,
        shared_origin_ids={"src-shared-1"},
    )

    replay_guard.close()
    collective_mem.close()

    summary: dict[str, Any] = {
        "demo_status": "COMPLETED",
        "runtime_mode": mode_cfg.describe(),
        "checks": {
            "valid_attestation_accepted": valid_eval["pipeline_accepted"],
            "replay_attack_blocked": not replay_eval["pipeline_accepted"],
            "tampered_attestation_blocked": not tampered_eval["pipeline_accepted"],
            "coordinator_authorization": bundle["coordinator_step"]["authorization"],
            "conflict_detected": bundle["collective_intelligence"]["conflict_detected"],
            "origin_warnings": bundle["collective_intelligence"]["origin_warnings"],
            "final_verified": bundle["final_verified"],
            "final_epistemic_state": bundle["final_epistemic_state"],
        },
        "bundle_sha256": bundle["bundle_sha256"],
        "report_path": str(report_file),
    }

    report_file.parent.mkdir(parents=True, exist_ok=True)
    report_file.write_text(
        json.dumps({"summary": summary, "audit_bundle": bundle}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return summary


if __name__ == "__main__":
    print(json.dumps(run_demo(), ensure_ascii=False, indent=2))
