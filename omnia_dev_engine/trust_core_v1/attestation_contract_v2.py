from __future__ import annotations

import re
from datetime import datetime
from typing import Any


REQUIRED_GATE_IDS = {
    "EXT-GATE-01",
    "EXT-GATE-02",
    "EXT-GATE-03",
    "EXT-GATE-04",
    "EXT-GATE-05",
}

ALLOWED_GATE_STATUSES = {
    "PENDING_EXTERNAL_ATTESTATION",
    "ATTESTED_EXTERNALLY",
}

SHA256_PATTERN = re.compile(r"^[a-fA-F0-9]{64}$")


def validate_attestation_contract(
    record: Any,
    expected_checkpoint_sha256: str,
) -> dict[str, Any]:

    errors: list[str] = []
    warnings: list[str] = []

    def fail(message: str) -> None:
        errors.append(message)

    if not isinstance(record, dict):
        return {
            "valid": False,
            "errors": ["ROOT_MUST_BE_OBJECT"],
            "warnings": [],
            "verified": False,
            "epistemic_state": "UNKNOWN_UNLESS_EXTERNALLY_ATTESTED",
        }

    required = {
        "record_id",
        "schema_version",
        "created_at_utc",
        "target_scope",
        "reference_checkpoint_sha256",
        "attestor",
        "non_self_referential_guarantees",
        "gate_attestations",
        "verified",
    }

    missing = required - set(record)
    for field in sorted(missing):
        fail(f"MISSING_FIELD:{field}")

    if errors:
        return _result(errors, warnings)

    for field in ("record_id", "schema_version", "target_scope"):
        value = record.get(field)
        if not isinstance(value, str) or not value.strip():
            fail(f"INVALID_FIELD:{field}")

    timestamp = record.get("created_at_utc")
    if not isinstance(timestamp, str):
        fail("INVALID_TIMESTAMP_TYPE")
    else:
        try:
            parsed = datetime.fromisoformat(
                timestamp.replace("Z", "+00:00")
            )
            if parsed.tzinfo is None:
                fail("TIMESTAMP_MUST_INCLUDE_TIMEZONE")
        except ValueError:
            fail("INVALID_ISO8601_TIMESTAMP")

    expected = expected_checkpoint_sha256
    actual = record.get("reference_checkpoint_sha256")

    if not isinstance(expected, str) or not SHA256_PATTERN.fullmatch(expected):
        fail("EXPECTED_CHECKPOINT_SHA256_INVALID")

    if not isinstance(actual, str) or not SHA256_PATTERN.fullmatch(actual):
        fail("RECORD_CHECKPOINT_SHA256_INVALID")
    elif isinstance(expected, str) and actual.lower() != expected.lower():
        fail("CHECKPOINT_SHA256_MISMATCH")

    if record.get("verified") is not False:
        fail("VERIFIED_MUST_REMAIN_FALSE")

    attestor = record.get("attestor")
    if not isinstance(attestor, dict):
        fail("ATTESTOR_MUST_BE_OBJECT")
        attestor = {}

    guarantees = record.get("non_self_referential_guarantees")
    if not isinstance(guarantees, dict):
        fail("GUARANTEES_MUST_BE_OBJECT")
        guarantees = {}

    for key in (
        "self_attested",
        "model_consensus_used",
        "legacy_mutated",
    ):
        if guarantees.get(key) is not False:
            fail(f"GUARANTEE_NOT_SATISFIED:{key}")

    gates = record.get("gate_attestations")
    if not isinstance(gates, list):
        fail("GATE_ATTESTATIONS_MUST_BE_LIST")
        gates = []

    seen: set[str] = set()
    attested_count = 0

    for index, gate in enumerate(gates):
        if not isinstance(gate, dict):
            fail(f"GATE_{index}_MUST_BE_OBJECT")
            continue

        gate_id = gate.get("gate_id")
        status = gate.get("status")

        if not isinstance(gate_id, str) or not gate_id.strip():
            fail(f"GATE_{index}_INVALID_ID")
            continue

        if gate_id in seen:
            fail(f"DUPLICATE_GATE:{gate_id}")
            continue

        seen.add(gate_id)

        if gate_id not in REQUIRED_GATE_IDS:
            fail(f"UNKNOWN_GATE:{gate_id}")

        if status not in ALLOWED_GATE_STATUSES:
            fail(f"INVALID_GATE_STATUS:{gate_id}")

        if status == "ATTESTED_EXTERNALLY":
            attested_count += 1
            evidence_ref = gate.get("evidence_ref")

            if not isinstance(evidence_ref, str) or not evidence_ref.strip():
                fail(f"MISSING_GATE_EVIDENCE:{gate_id}")

    missing_gates = REQUIRED_GATE_IDS - seen
    for gate_id in sorted(missing_gates):
        fail(f"MISSING_GATE:{gate_id}")

    if seen - REQUIRED_GATE_IDS:
        warnings.append("UNKNOWN_GATE_IDS_PRESENT")

    if attested_count:
        if attestor.get("independent_external_authority") is not True:
            fail("INDEPENDENT_AUTHORITY_REQUIRED")

        if not isinstance(attestor.get("authority_name"), str) or not attestor["authority_name"].strip():
            fail("ATTESTOR_AUTHORITY_NAME_REQUIRED")

        if not isinstance(attestor.get("signature_or_proof_ref"), str) or not attestor["signature_or_proof_ref"].strip():
            fail("ATTESTOR_PROOF_REFERENCE_REQUIRED")

    return _result(errors, warnings)


def _result(
    errors: list[str],
    warnings: list[str],
) -> dict[str, Any]:

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "verified": False,
        "epistemic_state": "UNKNOWN_UNLESS_EXTERNALLY_ATTESTED",
    }
