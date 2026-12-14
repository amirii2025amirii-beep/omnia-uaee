from __future__ import annotations

import hashlib
import json
from typing import Any

from omnia_dev_engine.trust_core_v1.external_attestation_hardening import (
    DEFAULT_EPISTEMIC_STATE,
)
from omnia_dev_engine.trust_core_v1.runtime_state_and_mode import RuntimeModeConfig


def build_unified_audit_bundle(
    *,
    e2e_result: dict[str, Any],
    attestation_evaluation: dict[str, Any],
    runtime_mode: RuntimeModeConfig,
    checkpoint_sha256: str,
) -> dict[str, Any]:
    """Combine coordinator E2E step output and hardened attestation result into a hash-sealed bundle."""
    bundle_core: dict[str, Any] = {
        "checkpoint_sha256": checkpoint_sha256,
        "runtime_mode": runtime_mode.describe(),
        "coordinator_step": {
            "authorization": e2e_result.get("authorization"),
            "validation_status": e2e_result.get("validation_status"),
            "verified": bool(e2e_result.get("verified", False)),
            "receipt_id": e2e_result.get("receipt_id"),
            "receipt_hash": e2e_result.get("receipt_hash"),
        },
        "attestation_pipeline": {
            "pipeline_accepted": bool(attestation_evaluation.get("pipeline_accepted", False)),
            "contract_valid": bool(attestation_evaluation.get("contract_valid", False)),
            "crypto_accepted": bool(attestation_evaluation.get("crypto_accepted", False)),
            "verified": bool(attestation_evaluation.get("verified", False)),
            "epistemic_state": attestation_evaluation.get(
                "epistemic_state", DEFAULT_EPISTEMIC_STATE
            ),
            "canonical_digest": attestation_evaluation.get("canonical_digest"),
            "attested_gates": list(attestation_evaluation.get("attested_gates", [])),
            "gate_statuses": dict(attestation_evaluation.get("gate_statuses", {})),
            "contract_errors": list(attestation_evaluation.get("contract_errors", [])),
            "crypto_reasons": list(attestation_evaluation.get("crypto_reasons", [])),
        },
        # Epistemic promotion stays locked unless externally attested under EXT-GATE-05
        "final_verified": False,
        "final_epistemic_state": DEFAULT_EPISTEMIC_STATE,
    }

    canonical_bytes = json.dumps(
        bundle_core,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    bundle_core["bundle_sha256"] = hashlib.sha256(canonical_bytes).hexdigest()
    return bundle_core
