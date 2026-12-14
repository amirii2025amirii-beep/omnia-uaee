from __future__ import annotations

import hashlib
import json
from typing import Any

from omnia_dev_engine.trust_core_v1.external_attestation_hardening import (
    DEFAULT_EPISTEMIC_STATE,
)

REQUIRED_ATTESTATION_FIELDS = (
    "attestor_id",
    "mission_id",
    "checkpoint_sha256",
    "issued_at_epoch",
    "expires_at_epoch",
    "evidence_sha256",
    "proof",
)


def _canonical_sha256(payload: dict[str, Any]) -> str:
    raw = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _deny_verdict(
    *,
    mission_id: str,
    checkpoint_sha256: str,
    deny_reason: str,
    attestor_id: str = "",
    attestation_sha256: str = "",
) -> dict[str, Any]:
    verdict: dict[str, Any] = {
        "mission_id": mission_id,
        "checkpoint_sha256": checkpoint_sha256,
        "attestor_id": attestor_id,
        "attestation_sha256": attestation_sha256,
        "accepted": False,
        "deny_reason": deny_reason,
        "authorization": "DENIED",
        "verified": False,
        "epistemic_state": DEFAULT_EPISTEMIC_STATE,
    }
    verdict["gate_sha256"] = _canonical_sha256(verdict)
    return verdict


def evaluate_external_attestation(
    *,
    runtime_mode: str,
    mission_id: str,
    checkpoint_sha256: str,
    raw_attestation: dict[str, Any] | None,
    trusted_attestors: set[str] | frozenset[str],
    now_epoch: float,
    expected_evidence_sha256: str | None = None,
    proof_verifier: Any = None,
) -> dict[str, Any]:
    try:
        if runtime_mode != "live_external":
            return _deny_verdict(
                mission_id=mission_id,
                checkpoint_sha256=checkpoint_sha256,
                deny_reason="MODE_NOT_LIVE_EXTERNAL",
            )
        if not isinstance(raw_attestation, dict) or not raw_attestation:
            return _deny_verdict(
                mission_id=mission_id,
                checkpoint_sha256=checkpoint_sha256,
                deny_reason="MISSING_ATTESTATION",
            )

        att_sha = _canonical_sha256(raw_attestation)
        for field in REQUIRED_ATTESTATION_FIELDS:
            if field not in raw_attestation or raw_attestation[field] in (None, ""):
                return _deny_verdict(
                    mission_id=mission_id,
                    checkpoint_sha256=checkpoint_sha256,
                    deny_reason="INVALID_SCHEMA",
                    attestor_id=str(raw_attestation.get("attestor_id") or ""),
                    attestation_sha256=att_sha,
                )

        attestor_id = str(raw_attestation["attestor_id"]).strip()
        if attestor_id not in trusted_attestors:
            return _deny_verdict(
                mission_id=mission_id,
                checkpoint_sha256=checkpoint_sha256,
                deny_reason="UNTRUSTED_ATTESTOR",
                attestor_id=attestor_id,
                attestation_sha256=att_sha,
            )

        if str(raw_attestation["mission_id"]) != mission_id:
            return _deny_verdict(
                mission_id=mission_id,
                checkpoint_sha256=checkpoint_sha256,
                deny_reason="MISSION_MISMATCH",
                attestor_id=attestor_id,
                attestation_sha256=att_sha,
            )

        if str(raw_attestation["checkpoint_sha256"]) != checkpoint_sha256:
            return _deny_verdict(
                mission_id=mission_id,
                checkpoint_sha256=checkpoint_sha256,
                deny_reason="CHECKPOINT_MISMATCH",
                attestor_id=attestor_id,
                attestation_sha256=att_sha,
            )

        issued_at = float(raw_attestation["issued_at_epoch"])
        expires_at = float(raw_attestation["expires_at_epoch"])
        if not (issued_at <= float(now_epoch) < expires_at):
            return _deny_verdict(
                mission_id=mission_id,
                checkpoint_sha256=checkpoint_sha256,
                deny_reason="EXPIRED_ATTESTATION",
                attestor_id=attestor_id,
                attestation_sha256=att_sha,
            )

        evidence_sha256 = str(raw_attestation["evidence_sha256"])
        if expected_evidence_sha256 and evidence_sha256 != expected_evidence_sha256:
            return _deny_verdict(
                mission_id=mission_id,
                checkpoint_sha256=checkpoint_sha256,
                deny_reason="DIGEST_MISMATCH",
                attestor_id=attestor_id,
                attestation_sha256=att_sha,
            )

        if not callable(proof_verifier) or not bool(proof_verifier(raw_attestation)):
            return _deny_verdict(
                mission_id=mission_id,
                checkpoint_sha256=checkpoint_sha256,
                deny_reason="INVALID_PROOF",
                attestor_id=attestor_id,
                attestation_sha256=att_sha,
            )

        verdict: dict[str, Any] = {
            "mission_id": mission_id,
            "checkpoint_sha256": checkpoint_sha256,
            "attestor_id": attestor_id,
            "attestation_sha256": att_sha,
            "evidence_sha256": evidence_sha256,
            "accepted": True,
            "deny_reason": None,
            "authorization": "ATTESTED_PENDING_POLICY",
            "verified": False,
            "epistemic_state": DEFAULT_EPISTEMIC_STATE,
        }
        verdict["gate_sha256"] = _canonical_sha256(verdict)
        return verdict
    except Exception:
        return _deny_verdict(
            mission_id=mission_id,
            checkpoint_sha256=checkpoint_sha256,
            deny_reason="GATEWAY_ERROR",
        )
