from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
from typing import Any

from omnia_dev_engine.trust_core_v1.collective_orchestration import (
    ComputeTarget,
    UniversalIntelligenceOrchestrator,
)
from omnia_dev_engine.trust_core_v1.external_attestation_hardening import (
    DEFAULT_EPISTEMIC_STATE,
)
from omnia_dev_engine.trust_core_v1.runtime_state_and_mode import RuntimeModeConfig


@dataclass(frozen=True)
class ExecutionEnvelope:
    """Structural execution contract for an orchestrated subtask under governance locks."""

    envelope_id: str
    mission_id: str
    subtask_id: str
    assigned_agent: str
    compute_target_id: str
    backend_kind: str
    execution_lane: str
    authorization: str = "DENIED"
    verified: bool = False
    epistemic_state: str = DEFAULT_EPISTEMIC_STATE
    constraints: dict[str, Any] = field(default_factory=dict)
    envelope_sha256: str = ""

    def to_dict(self) -> dict[str, Any]:
        base = {
            "envelope_id": self.envelope_id,
            "mission_id": self.mission_id,
            "subtask_id": self.subtask_id,
            "assigned_agent": self.assigned_agent,
            "compute_target_id": self.compute_target_id,
            "backend_kind": self.backend_kind,
            "execution_lane": self.execution_lane,
            "authorization": self.authorization,
            "verified": self.verified,
            "epistemic_state": self.epistemic_state,
            "constraints": self.constraints,
        }
        digest = self.envelope_sha256 or hashlib.sha256(
            json.dumps(base, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        return {**base, "envelope_sha256": digest}


class ComputeExecutionRouter:
    """Translates an orchestrated mission plan into locked structural execution envelopes."""

    def __init__(self, orchestrator: UniversalIntelligenceOrchestrator | None = None) -> None:
        self.orchestrator = orchestrator or UniversalIntelligenceOrchestrator()

    def build_envelopes(
        self,
        *,
        mission_id: str,
        objective: str,
        subtasks: list[dict[str, Any]],
        compute_targets: list[ComputeTarget],
        mode_config: RuntimeModeConfig,
    ) -> dict[str, Any]:
        plan = self.orchestrator.plan_mission(
            mission_id=mission_id,
            objective=objective,
            subtasks=subtasks,
            compute_targets=compute_targets,
            mode_config=mode_config,
        )
        mode_info = plan["mode"]
        live_active = bool(mode_info["live_external_active"])
        lane = "GATED_EXTERNAL_CANDIDATE" if live_active else "SIMULATED_LOCAL"

        envelopes: list[dict[str, Any]] = []
        for idx, item in enumerate(plan["assignments"], start=1):
            subtask_id = str(item["subtask_id"])
            env_core = {
                "envelope_id": f"env-{mission_id}-{idx:02d}",
                "mission_id": mission_id,
                "subtask_id": subtask_id,
                "assigned_agent": str(item["assigned_agent"]),
                "compute_target_id": str(item["compute_target"]),
                "backend_kind": str(item["backend_kind"]),
                "execution_lane": lane,
                "authorization": "DENIED",
                "verified": False,
                "epistemic_state": DEFAULT_EPISTEMIC_STATE,
                "constraints": {
                    "risk_level": item.get("risk_level", "MEDIUM"),
                    "requires_authorization_gate": True,
                    "self_attestation_allowed": False,
                    "epistemic_promotion_requires_ext_gate_05": bool(
                        mode_info["epistemic_promotion_requires_external_gate_05"]
                    ),
                },
            }
            env_sha = hashlib.sha256(
                json.dumps(env_core, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
            ).hexdigest()
            envelope = ExecutionEnvelope(
                envelope_id=env_core["envelope_id"],
                mission_id=env_core["mission_id"],
                subtask_id=env_core["subtask_id"],
                assigned_agent=env_core["assigned_agent"],
                compute_target_id=env_core["compute_target_id"],
                backend_kind=env_core["backend_kind"],
                execution_lane=env_core["execution_lane"],
                authorization=env_core["authorization"],
                verified=env_core["verified"],
                epistemic_state=env_core["epistemic_state"],
                constraints=env_core["constraints"],
                envelope_sha256=env_sha,
            )
            envelopes.append(envelope.to_dict())

        return {
            "mission_id": mission_id,
            "objective": objective,
            "mode": mode_info,
            "lane": lane,
            "envelope_count": len(envelopes),
            "envelopes": envelopes,
        }
