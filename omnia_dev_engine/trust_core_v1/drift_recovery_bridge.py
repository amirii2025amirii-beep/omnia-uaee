from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
from typing import Any

from omnia_dev_engine.trust_core_v1.external_attestation_hardening import (
    DEFAULT_EPISTEMIC_STATE,
)


@dataclass(frozen=True)
class DriftRecoveryDecision:
    """Deterministic structural recovery record anchored to a reference checkpoint."""

    mission_id: str
    checkpoint_sha256: str
    recovery_action: str  # "ALIGNED_HOLD" | "ROLLBACK_TO_CHECKPOINT"
    drift_detected: bool
    triggers: list[str] = field(default_factory=list)
    authorization: str = "DENIED"
    verified: bool = False
    epistemic_state: str = DEFAULT_EPISTEMIC_STATE
    recovery_sha256: str = ""

    def to_dict(self) -> dict[str, Any]:
        core = {
            "mission_id": self.mission_id,
            "checkpoint_sha256": self.checkpoint_sha256,
            "recovery_action": self.recovery_action,
            "drift_detected": self.drift_detected,
            "triggers": list(self.triggers),
            "authorization": self.authorization,
            "verified": self.verified,
            "epistemic_state": self.epistemic_state,
        }
        digest = self.recovery_sha256 or hashlib.sha256(
            json.dumps(core, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        return {**core, "recovery_sha256": digest}


class DriftRecoveryController:
    """Evaluates orchestration, collective synthesis, and attestation signals for drift."""

    def evaluate_drift(
        self,
        *,
        mission_id: str,
        checkpoint_sha256: str,
        collective_synthesis: dict[str, Any] | None = None,
        attestation_evaluation: dict[str, Any] | None = None,
        explicit_drift_signals: list[str] | None = None,
    ) -> dict[str, Any]:
        triggers: list[str] = []

        for sig in explicit_drift_signals or []:
            cleaned = str(sig).strip()
            if cleaned:
                triggers.append(f"EXPLICIT_SIGNAL:{cleaned}")

        if isinstance(collective_synthesis, dict):
            if collective_synthesis.get("conflict_detected"):
                triggers.append("COLLECTIVE_CONFLICT_DETECTED")
            for warn in collective_synthesis.get("origin_warnings") or []:
                triggers.append(f"ORIGIN_WARNING:{warn}")

        if isinstance(attestation_evaluation, dict):
            if not attestation_evaluation.get("pipeline_accepted", False):
                triggers.append("ATTESTATION_PIPELINE_NOT_ACCEPTED")
            for err in attestation_evaluation.get("contract_errors") or []:
                triggers.append(f"CONTRACT_ERROR:{err}")
            for reason in attestation_evaluation.get("crypto_reasons") or []:
                triggers.append(f"CRYPTO_REASON:{reason}")

        ordered_triggers = sorted(set(triggers))
        drift_detected = len(ordered_triggers) > 0
        action = "ROLLBACK_TO_CHECKPOINT" if drift_detected else "ALIGNED_HOLD"

        core = {
            "mission_id": mission_id,
            "checkpoint_sha256": checkpoint_sha256,
            "recovery_action": action,
            "drift_detected": drift_detected,
            "triggers": ordered_triggers,
            "authorization": "DENIED",
            "verified": False,
            "epistemic_state": DEFAULT_EPISTEMIC_STATE,
        }
        digest = hashlib.sha256(
            json.dumps(core, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        return DriftRecoveryDecision(**core, recovery_sha256=digest).to_dict()
