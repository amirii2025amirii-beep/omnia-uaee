from __future__ import annotations

import hashlib
import json
from typing import Any

from omnia_dev_engine.trust_core_v1.governance_lineage_summary import (
    build_governance_lineage_summary,
)


def attach_lineage_summary_to_bundle(
    *,
    bundle: dict[str, Any],
    mission_id: str,
    recovery_sha256_list: list[str] | None = None,
    snapshot_sha256: str = "",
    registry_sha256: str = "",
    sync_sha256: str = "",
    attestation_gate_sha256: str = "",
    authorization_decision_sha256: str = "",
    execution_outcome: str = "",
    execution_sha256: str = "",
) -> dict[str, Any]:
    """Attach a deterministic governance lineage summary and re-seal bundle_sha256."""
    orch = bundle.get("orchestration") if isinstance(bundle.get("orchestration"), dict) else {}
    env_list = list(orch.get("envelope_sha256_list") or [])
    base_bundle_sha = str(bundle.get("bundle_sha256") or "")

    lineage = build_governance_lineage_summary(
        mission_id=mission_id,
        envelope_sha256_list=env_list,
        recovery_sha256_list=recovery_sha256_list or [],
        snapshot_sha256=snapshot_sha256,
        registry_sha256=registry_sha256,
        sync_sha256=sync_sha256,
        bundle_sha256=base_bundle_sha,
        attestation_gate_sha256=attestation_gate_sha256,
        authorization_decision_sha256=authorization_decision_sha256,
        execution_outcome=execution_outcome,
        execution_sha256=execution_sha256,
    )
    updated_core: dict[str, Any] = {
        **{k: v for k, v in bundle.items() if k != "bundle_sha256"},
        "governance_lineage": lineage,
    }
    encoded = json.dumps(
        updated_core, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    updated_core["bundle_sha256"] = hashlib.sha256(encoded).hexdigest()
    return updated_core
