from __future__ import annotations

from typing import Any

from omnia_dev_engine.trust_core_v1.attestation_contract_v2 import (
    REQUIRED_GATE_IDS,
    validate_attestation_contract,
)
from omnia_dev_engine.trust_core_v1.external_attestation_hardening import (
    DEFAULT_EPISTEMIC_STATE,
    ReplayGuard,
    verify_signed_external_attestation,
)


def evaluate_hardened_attestation_contract(
    record: dict[str, Any],
    *,
    expected_checkpoint_sha256: str,
    secret_key: bytes | str,
    evaluated_at_utc: str,
    replay_guard: ReplayGuard | None = None,
    max_age_seconds: int = 3600,
    max_future_skew_seconds: int = 120,
) -> dict[str, Any]:
    """Run structural contract_v2 validation together with cryptographic/replay checks."""
    contract_res = validate_attestation_contract(record, expected_checkpoint_sha256)
    crypto_res = verify_signed_external_attestation(
        record,
        expected_checkpoint_sha256=expected_checkpoint_sha256,
        secret_key=secret_key,
        evaluated_at_utc=evaluated_at_utc,
        replay_guard=replay_guard,
        max_age_seconds=max_age_seconds,
        max_future_skew_seconds=max_future_skew_seconds,
    )

    gates = record.get("gate_attestations") if isinstance(record, dict) else None
    gate_statuses: dict[str, str] = {}
    attested_gates: list[str] = []
    if isinstance(gates, list):
        for g in gates:
            if isinstance(g, dict) and isinstance(g.get("gate_id"), str):
                gid = g["gate_id"]
                st = str(g.get("status", ""))
                gate_statuses[gid] = st
                if st == "ATTESTED_EXTERNALLY":
                    attested_gates.append(gid)

    contract_ok = bool(contract_res.get("valid")) and len(contract_res.get("errors", [])) == 0
    crypto_ok = bool(crypto_res.get("accepted"))
    pipeline_accepted = contract_ok and crypto_ok

    return {
        "pipeline_accepted": pipeline_accepted,
        "contract_valid": contract_ok,
        "crypto_accepted": crypto_ok,
        # Intentionally kept False until explicit EXT-GATE-05 external promotion policy runs
        "verified": False,
        "epistemic_state": DEFAULT_EPISTEMIC_STATE,
        "canonical_digest": crypto_res.get("canonical_digest"),
        "required_gates": sorted(REQUIRED_GATE_IDS),
        "attested_gates": sorted(attested_gates),
        "gate_statuses": gate_statuses,
        "contract_errors": contract_res.get("errors", []),
        "contract_warnings": contract_res.get("warnings", []),
        "crypto_reasons": crypto_res.get("reasons", []),
    }
