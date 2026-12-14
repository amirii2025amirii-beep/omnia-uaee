from __future__ import annotations

import hashlib
import json
from typing import Any

from omnia_dev_engine.trust_core_v1.external_attestation_hardening import (
    DEFAULT_EPISTEMIC_STATE,
)


def build_governance_lineage_summary(
    *,
    mission_id: str,
    envelope_sha256_list: list[str] | None = None,
    recovery_sha256_list: list[str] | None = None,
    snapshot_sha256: str = "",
    registry_sha256: str = "",
    sync_sha256: str = "",
    bundle_sha256: str = "",
    attestation_gate_sha256: str = "",
    authorization_decision_sha256: str = "",
    execution_outcome: str = "",
    execution_sha256: str = "",
) -> dict[str, Any]:
    lineage_core: dict[str, Any] = {
        "mission_id": mission_id,
        "envelope_sha256_list": list(envelope_sha256_list or []),
        "recovery_sha256_list": list(recovery_sha256_list or []),
        "snapshot_sha256": snapshot_sha256,
        "registry_sha256": registry_sha256,
        "sync_sha256": sync_sha256,
        "bundle_sha256": bundle_sha256,
        "attestation_gate_sha256": attestation_gate_sha256,
        "authorization_decision_sha256": authorization_decision_sha256,
        "execution_outcome": execution_outcome,
        "execution_sha256": execution_sha256,
        "authorization": "DENIED",
        "verified": False,
        "epistemic_state": DEFAULT_EPISTEMIC_STATE,
    }
    lineage_bytes = json.dumps(
        lineage_core, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    lineage_core["lineage_sha256"] = hashlib.sha256(lineage_bytes).hexdigest()
    return lineage_core
