from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from omnia_dev_engine.trust_core_v1.collective_orchestration import (
    ComputeTarget,
    PersistentCollectiveMemory,
)
from omnia_dev_engine.trust_core_v1.collective_audit_bridge import (
    run_collective_governed_step,
)
from omnia_dev_engine.trust_core_v1.drift_recovery_bridge import DriftRecoveryController
from omnia_dev_engine.trust_core_v1.execution_envelope_store import (
    PersistentExecutionEnvelopeStore,
)
from omnia_dev_engine.trust_core_v1.lineage_audit_hook import (
    attach_lineage_summary_to_bundle,
)
from omnia_dev_engine.trust_core_v1.recovery_ledger_store import (
    PersistentRecoveryLedgerStore,
)
from omnia_dev_engine.trust_core_v1.registry_sync_bridge import (
    build_synced_governance_view,
)
from omnia_dev_engine.trust_core_v1.runtime_state_and_mode import RuntimeModeConfig
from omnia_dev_engine.trust_core_v1.authorization_gate import AuthorizationGate
from omnia_dev_engine.trust_core_v1.external_attestation_gate import (
    evaluate_external_attestation,
)
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyEngine, PolicyRule


def main() -> None:
    mission_id = "m-demo-01"
    topic = "omnia-trust-core-governance"
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        mem = PersistentCollectiveMemory(tmp_path / "collective.sqlite")
        env_store = PersistentExecutionEnvelopeStore(tmp_path / "envelopes.sqlite")
        rec_ledger = PersistentRecoveryLedgerStore(tmp_path / "recovery.sqlite")
        try:
            mode_cfg = RuntimeModeConfig(mode="offline_mock")
            checkpoint_sha = "a" * 64
            gate_verdict = evaluate_external_attestation(
                runtime_mode=str(mode_cfg.mode),
                mission_id=mission_id,
                checkpoint_sha256=checkpoint_sha,
                raw_attestation=None,
                trusted_attestors=set(),
                now_epoch=1765700000.0,
            )
            pol_engine = PolicyEngine()
            pol_engine.add_rule(
                PolicyRule(
                    rule_id="R-DEMO-ALLOW",
                    action_type="inspect",
                    risk_level="LOW",
                    verdict="ALLOW",
                    allowed_scopes=("mission:inspect",),
                )
            )
            auth_gate = AuthorizationGate(policy_engine=pol_engine)
            auth_rec = auth_gate.request_with_attestation(
                authorization_id=f"auth-{mission_id}",
                action_id=f"act-{mission_id}",
                subject_id="agent-a",
                action_type="inspect",
                scope="mission:inspect",
                risk_level="LOW",
                requested_at="2026-12-14T00:00:00Z",
                gate_verdict=gate_verdict,
            )
            bundle = run_collective_governed_step(
                mission_id=mission_id,
                objective="Verify default-deny governed execution in offline_mock",
                topic=topic,
                subtasks=[{"id": "st-1", "title": "Inspect policy invariants"}],
                contributions=[
                    {
                        "contributor_id": "agent-a",
                        "origin_id": "origin-1",
                        "claim": "Default-deny remains active without external attestation",
                        "confidence": 0.9,
                    }
                ],
                compute_targets=[
                    ComputeTarget(target_id="local-cpu", backend_kind="offline_mock", supports_live_external=False)
                ],
                mode_config=mode_cfg,
                collective_memory=mem,
                attestation_evaluation=gate_verdict,
                checkpoint_sha256=checkpoint_sha,
                recorded_at="2026-12-14T00:00:00Z",
                envelope_store=env_store,
                recovery_ledger=rec_ledger,
                include_mission_snapshot=True,
            )
            recs = rec_ledger.list_by_mission(mission_id)
            rec_hashes = [str(r.get("decision_sha256", "")) for r in recs]
            synced = build_synced_governance_view(
                active_mission_id=mission_id,
                active_topic=topic,
                mission_ids=[mission_id],
                topics=[topic],
                collective_memory=mem,
                envelope_store=env_store,
                recovery_ledger=rec_ledger,
            )
            snap_sha = str(
                (bundle.get("mission_state_snapshot") or {}).get("snapshot_sha256", "")
            )
            reg_sha = str(
                (synced.get("mission_registry_index") or {}).get("registry_sha256", "")
            )
            auth_payload = (
                vars(auth_rec)
                if hasattr(auth_rec, "__dict__")
                else (auth_rec if isinstance(auth_rec, dict) else {"decision": getattr(auth_rec, "decision", "DENIED")})
            )
            auth_decision_sha = hashlib.sha256(
                json.dumps(auth_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
            ).hexdigest()

            exec_obj = locals().get("executed")
            if exec_obj is not None:
                exec_payload = (
                    vars(exec_obj)
                    if hasattr(exec_obj, "__dict__")
                    else (exec_obj if isinstance(exec_obj, dict) else {"value": str(exec_obj)})
                )
                exec_outcome = str(
                    exec_payload.get("status")
                    or exec_payload.get("outcome")
                    or ("EXECUTED" if str(getattr(auth_rec, "decision", "")) == "AUTHORIZED" else "BLOCKED")
                )
            else:
                exec_outcome = "BLOCKED" if str(getattr(auth_rec, "decision", "")) == "DENIED" else "NOT_EXECUTED"
                exec_payload = {"mission_id": mission_id, "outcome": exec_outcome}

            exec_sha = hashlib.sha256(
                json.dumps(exec_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
            ).hexdigest()

            final_bundle = attach_lineage_summary_to_bundle(
                bundle=bundle,
                mission_id=mission_id,
                recovery_sha256_list=rec_hashes,
                snapshot_sha256=snap_sha,
                registry_sha256=reg_sha,
                sync_sha256=str(synced.get("sync_sha256", "")),
                attestation_gate_sha256=str(gate_verdict.get("gate_sha256", "")),
                authorization_decision_sha256=auth_decision_sha,
                execution_outcome=exec_outcome,
                execution_sha256=exec_sha,
            )
            lineage_obj = final_bundle.get("governance_lineage") or {}
            orch_obj = final_bundle.get("orchestration") or {}
            summary = {
                "mission_id": mission_id,
                "mode": str(mode_cfg.mode),
                "final_verified": final_bundle.get("final_verified"),
                "final_epistemic_state": final_bundle.get("final_epistemic_state"),
                "self_attestation_allowed": orch_obj.get("self_attestation_allowed"),
                "lineage_authorization": lineage_obj.get("authorization"),
                "gate_accepted": gate_verdict.get("accepted"),
                "gate_deny_reason": gate_verdict.get("deny_reason"),
                "authorization_decision": auth_rec.decision,
                "authorization_decision_sha256": lineage_obj.get("authorization_decision_sha256"),
                "execution_outcome": lineage_obj.get("execution_outcome"),
                "execution_sha256": lineage_obj.get("execution_sha256"),
                "bundle_sha256": final_bundle.get("bundle_sha256"),
                "lineage_sha256": lineage_obj.get("lineage_sha256"),
            }
            print(json.dumps(summary, ensure_ascii=False, indent=2))
        finally:
            mem.close()
            env_store.close()
            rec_ledger.close()


if __name__ == "__main__":
    main()
