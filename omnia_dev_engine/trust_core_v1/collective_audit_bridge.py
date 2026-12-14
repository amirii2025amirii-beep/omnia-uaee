from __future__ import annotations

import hashlib
import json
from typing import Any

from omnia_dev_engine.trust_core_v1.audit_bundle import build_unified_audit_bundle
from omnia_dev_engine.trust_core_v1.collective_orchestration import (
    CollectiveIntelligenceSynthesizer,
    ComputeTarget,
    PersistentCollectiveMemory,
    UniversalIntelligenceOrchestrator,
)
from omnia_dev_engine.trust_core_v1.compute_execution_router import (
    ComputeExecutionRouter,
)
from omnia_dev_engine.trust_core_v1.drift_recovery_bridge import (
    DriftRecoveryController,
)
from omnia_dev_engine.trust_core_v1.execution_envelope_store import (
    PersistentExecutionEnvelopeStore,
)
from omnia_dev_engine.trust_core_v1.external_attestation_hardening import (
    DEFAULT_EPISTEMIC_STATE,
)
from omnia_dev_engine.trust_core_v1.integration_coordinator import TrustCoreV1Coordinator
from omnia_dev_engine.trust_core_v1.mission_state_snapshot import (
    build_mission_state_snapshot,
)
from omnia_dev_engine.trust_core_v1.recovery_ledger_store import (
    PersistentRecoveryLedgerStore,
)
from omnia_dev_engine.trust_core_v1.runtime_state_and_mode import RuntimeModeConfig
from omnia_dev_engine.trust_core_v1.universal_data_model import (
    Action,
    Agent,
    Claim,
    Evidence,
    Source,
    Task,
)


def run_collective_governed_step(
    *,
    mission_id: str,
    objective: str,
    topic: str,
    subtasks: list[dict[str, Any]],
    contributions: list[dict[str, Any]],
    compute_targets: list[ComputeTarget],
    mode_config: RuntimeModeConfig,
    collective_memory: PersistentCollectiveMemory,
    attestation_evaluation: dict[str, Any],
    checkpoint_sha256: str,
    recorded_at: str,
    shared_origin_ids: set[str] | None = None,
    envelope_store: PersistentExecutionEnvelopeStore | None = None,
    explicit_drift_signals: list[str] | None = None,
    recovery_ledger: PersistentRecoveryLedgerStore | None = None,
    include_mission_snapshot: bool = False,
) -> dict[str, Any]:
    orchestrator = UniversalIntelligenceOrchestrator()
    plan = orchestrator.plan_mission(
        mission_id=mission_id,
        objective=objective,
        subtasks=subtasks,
        compute_targets=compute_targets,
        mode_config=mode_config,
    )

    router = ComputeExecutionRouter(orchestrator=orchestrator)
    envelope_batch = router.build_envelopes(
        mission_id=mission_id,
        objective=objective,
        subtasks=subtasks,
        compute_targets=compute_targets,
        mode_config=mode_config,
    )
    envelopes = envelope_batch["envelopes"]
    if envelope_store is not None:
        envelope_store.save_envelopes(envelopes)

    synthesizer = CollectiveIntelligenceSynthesizer()
    synthesis = synthesizer.synthesize(
        topic=topic,
        contributions=contributions,
        shared_origin_ids=shared_origin_ids,
    )
    knowledge_digest = collective_memory.store_knowledge(synthesis)

    recovery_controller = DriftRecoveryController()
    drift_recovery = recovery_controller.evaluate_drift(
        mission_id=mission_id,
        checkpoint_sha256=checkpoint_sha256,
        collective_synthesis=synthesis,
        attestation_evaluation=attestation_evaluation,
        explicit_drift_signals=explicit_drift_signals,
    )
    if recovery_ledger is not None:
        recovery_ledger.record_decision(drift_recovery)

    synth_bytes = json.dumps(
        synthesis, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    synth_sha256 = hashlib.sha256(synth_bytes).hexdigest()

    agent = Agent(
        agent_id=f"ag-{mission_id}",
        agent_name="CollectiveGovernor",
        provider=str(mode_config.mode),
        model="trust-core-v1",
        model_version="1.0.0",
        created_at=recorded_at,
    )
    task = Task(
        task_id=f"tk-{mission_id}",
        objective=objective,
        created_at=recorded_at,
    )
    action = Action(
        action_id=f"act-{mission_id}",
        task_id=task.task_id,
        agent_id=agent.agent_id,
        action_type="COLLECTIVE_SYNTHESIS_RECORD",
        created_at=recorded_at,
    )
    source = Source(
        source_id=f"src-{mission_id}",
        source_type="COLLECTIVE_MEMORY_SNAPSHOT",
        locator=f"sqlite://{collective_memory.db_path}#{knowledge_digest[:16]}",
        acquired_at=recorded_at,
        content_hash=synth_sha256,
    )
    claim = Claim(
        claim_id=f"clm-{mission_id}",
        claim_text=synthesis.get("candidate_claim") or "No candidate claim synthesized",
        task_id=task.task_id,
        agent_id=agent.agent_id,
        created_at=recorded_at,
        source_ids=(source.source_id,),
        status="UNKNOWN",
    )
    ev = Evidence(
        evidence_id=f"ev-{mission_id}",
        evidence_type="COLLECTIVE_SYNTHESIS_TRACE",
        content_hash=knowledge_digest,
        source_id=source.source_id,
        claim_id=claim.claim_id,
        observed_at=recorded_at,
        collected_at=recorded_at,
        verification_status="UNKNOWN",
    )

    coord = TrustCoreV1Coordinator()
    try:
        e2e_result = coord.record_end_to_end_step(
            agent=agent,
            task=task,
            action=action,
            source=source,
            claim=claim,
            ev=ev,
            chain_id=f"chain-{mission_id}",
            scope="OMNIA_COLLECTIVE_TRUST_CORE_V1",
            risk_level="MEDIUM",
            receipt_id=f"rcpt-{mission_id}",
            recorded_at=recorded_at,
        )
    finally:
        coord.close()

    base_bundle = build_unified_audit_bundle(
        e2e_result=e2e_result,
        attestation_evaluation=attestation_evaluation,
        runtime_mode=mode_config,
        checkpoint_sha256=checkpoint_sha256,
    )

    envelope_digests = [str(e.get("envelope_sha256", "")) for e in envelopes]
    extended_core: dict[str, Any] = {
        **{k: v for k, v in base_bundle.items() if k != "bundle_sha256"},
        "orchestration": {
            "mission_id": mission_id,
            "subtask_count": len(plan["assignments"]),
            "execution_lane": envelope_batch["lane"],
            "envelope_count": len(envelopes),
            "envelope_sha256_list": envelope_digests,
            "self_attestation_allowed": plan["self_attestation_allowed"],
        },
        "collective_intelligence": {
            "topic": topic,
            "knowledge_digest": knowledge_digest,
            "conflict_detected": synthesis["conflict_detected"],
            "origin_warnings": synthesis["origin_warnings"],
            "verified": False,
            "epistemic_state": DEFAULT_EPISTEMIC_STATE,
        },
        "drift_recovery": drift_recovery,
    }
    if include_mission_snapshot:
        extended_core["mission_state_snapshot"] = build_mission_state_snapshot(
            mission_id=mission_id,
            topic=topic,
            collective_memory=collective_memory,
            envelope_store=envelope_store,
            recovery_ledger=recovery_ledger,
        )

    extended_bytes = json.dumps(
        extended_core, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    extended_core["bundle_sha256"] = hashlib.sha256(extended_bytes).hexdigest()
    return extended_core
