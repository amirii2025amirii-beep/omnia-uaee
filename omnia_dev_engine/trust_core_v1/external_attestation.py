from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
from typing import Any


VALID_GATE_STATUSES = {
    "PENDING_EXTERNAL_ATTESTATION",
    "ATTESTED_EXTERNALLY",
    "REJECTED",
}


@dataclass(frozen=True)
class AttestorIdentity:
    authority_name: str
    authority_type: str
    independent_external_authority: bool
    signature_or_proof_ref: str


@dataclass(frozen=True)
class NonSelfReferentialGuarantees:
    self_attested: bool = False
    model_consensus_used: bool = False
    legacy_mutated: bool = False


@dataclass(frozen=True)
class GateAttestationEntry:
    gate_id: str
    status: str = "PENDING_EXTERNAL_ATTESTATION"
    evidence_ref: str = ""
    notes: str = ""


@dataclass(frozen=True)
class ExternalAttestationRecord:
    record_id: str
    schema_version: str
    created_at_utc: str
    target_scope: str
    reference_checkpoint_sha256: str
    attestor: AttestorIdentity
    guarantees: NonSelfReferentialGuarantees
    gate_attestations: tuple[GateAttestationEntry, ...] = field(default_factory=tuple)
    verified: bool = False

    def canonical_digest(self) -> str:
        payload = {
            "record_id": self.record_id,
            "schema_version": self.schema_version,
            "created_at_utc": self.created_at_utc,
            "target_scope": self.target_scope,
            "reference_checkpoint_sha256": self.reference_checkpoint_sha256,
            "attestor": {
                "authority_name": self.attestor.authority_name,
                "authority_type": self.attestor.authority_type,
                "independent_external_authority": self.attestor.independent_external_authority,
                "signature_or_proof_ref": self.attestor.signature_or_proof_ref,
            },
            "guarantees": {
                "self_attested": self.guarantees.self_attested,
                "model_consensus_used": self.guarantees.model_consensus_used,
                "legacy_mutated": self.guarantees.legacy_mutated,
            },
            "gate_attestations": [
                {
                    "gate_id": g.gate_id,
                    "status": g.status,
                    "evidence_ref": g.evidence_ref,
                    "notes": g.notes,
                }
                for g in self.gate_attestations
            ],
        }
        canonical_bytes = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()


@dataclass(frozen=True)
class AttestationEvaluationResult:
    record_id: str
    accepted_structure: bool
    external_authority_confirmed: bool
    attested_gate_ids: tuple[str, ...]
    record_sha256: str
    errors: tuple[str, ...]
    warnings: tuple[str, ...]
    verified: bool
    epistemic_state: str


def parse_attestation_record(raw: dict[str, Any]) -> tuple[ExternalAttestationRecord | None, list[str]]:
    errors: list[str] = []
    if not isinstance(raw, dict):
        return None, ["Attestation payload must be a JSON object."]

    for req in (
        "record_id",
        "schema_version",
        "target_scope",
        "reference_checkpoint_sha256",
        "attestor",
        "non_self_referential_guarantees",
    ):
        if req not in raw:
            errors.append(f"Missing required field: {req}")

    if errors:
        return None, errors

    att_raw = raw["attestor"]
    if not isinstance(att_raw, dict):
        return None, ["Field 'attestor' must be an object."]

    guar_raw = raw["non_self_referential_guarantees"]
    if not isinstance(guar_raw, dict):
        return None, ["Field 'non_self_referential_guarantees' must be an object."]

    gates_raw = raw.get("gate_attestations", [])
    if not isinstance(gates_raw, list):
        return None, ["Field 'gate_attestations' must be a list."]

    parsed_gates: list[GateAttestationEntry] = []
    for idx, item in enumerate(gates_raw):
        if not isinstance(item, dict):
            errors.append(f"gate_attestations[{idx}] must be an object.")
            continue
        gid = str(item.get("gate_id", "")).strip()
        status = str(item.get("status", "PENDING_EXTERNAL_ATTESTATION")).strip()
        if not gid:
            errors.append(f"gate_attestations[{idx}] missing gate_id.")
            continue
        if status not in VALID_GATE_STATUSES:
            errors.append(f"gate_attestations[{idx}] ({gid}) invalid status: {status}")
            continue
        parsed_gates.append(
            GateAttestationEntry(
                gate_id=gid,
                status=status,
                evidence_ref=str(item.get("evidence_ref", "")).strip(),
                notes=str(item.get("notes", "")).strip(),
            )
        )

    if errors:
        return None, errors

    attestor = AttestorIdentity(
        authority_name=str(att_raw.get("authority_name", "")).strip(),
        authority_type=str(att_raw.get("authority_type", "")).strip(),
        independent_external_authority=bool(
            att_raw.get("independent_external_authority", False)
        ),
        signature_or_proof_ref=str(att_raw.get("signature_or_proof_ref", "")).strip(),
    )

    guarantees = NonSelfReferentialGuarantees(
        self_attested=bool(guar_raw.get("self_attested", False)),
        model_consensus_used=bool(guar_raw.get("model_consensus_used", False)),
        legacy_mutated=bool(guar_raw.get("legacy_mutated", False)),
    )

    record = ExternalAttestationRecord(
        record_id=str(raw.get("record_id", "")).strip(),
        schema_version=str(raw.get("schema_version", "")).strip(),
        created_at_utc=str(
            raw.get("created_at_utc") or datetime.now(timezone.utc).isoformat()
        ).strip(),
        target_scope=str(raw.get("target_scope", "")).strip(),
        reference_checkpoint_sha256=str(
            raw.get("reference_checkpoint_sha256", "")
        ).strip(),
        attestor=attestor,
        guarantees=guarantees,
        gate_attestations=tuple(parsed_gates),
        verified=False,
    )
    return record, []


def evaluate_external_attestation(
    raw_record: dict[str, Any],
    expected_checkpoint_sha256: str | None = None,
    allowed_gate_ids: set[str] | None = None,
) -> AttestationEvaluationResult:
    errors: list[str] = []
    warnings: list[str] = []

    record, parse_errors = parse_attestation_record(raw_record)
    if record is None or parse_errors:
        rid = str(raw_record.get("record_id", "")).strip() if isinstance(raw_record, dict) else ""
        return AttestationEvaluationResult(
            record_id=rid,
            accepted_structure=False,
            external_authority_confirmed=False,
            attested_gate_ids=(),
            record_sha256="",
            errors=tuple(parse_errors or ["Invalid attestation record."]),
            warnings=(),
            verified=False,
            epistemic_state="UNKNOWN_UNLESS_EXTERNALLY_ATTESTED",
        )

    if not record.record_id:
        errors.append("record_id must not be empty.")
    if not record.schema_version:
        errors.append("schema_version must not be empty.")
    if not record.target_scope:
        errors.append("target_scope must not be empty.")

    if record.guarantees.self_attested:
        errors.append("Forbidden: self_attested cannot be True.")
    if record.guarantees.model_consensus_used:
        errors.append("Forbidden: model_consensus_used cannot be True.")
    if record.guarantees.legacy_mutated:
        errors.append("Forbidden: legacy_mutated cannot be True.")

    if not record.reference_checkpoint_sha256:
        warnings.append("reference_checkpoint_sha256 is empty.")
    elif (
        expected_checkpoint_sha256
        and record.reference_checkpoint_sha256 != expected_checkpoint_sha256
    ):
        errors.append(
            "reference_checkpoint_sha256 does not match expected checkpoint digest."
        )

    if not record.attestor.authority_name:
        warnings.append("attestor.authority_name is empty.")
    if not record.attestor.signature_or_proof_ref:
        warnings.append("attestor.signature_or_proof_ref is empty.")

    external_authority_confirmed = (
        record.attestor.independent_external_authority
        and not record.guarantees.self_attested
        and not record.guarantees.model_consensus_used
        and not record.guarantees.legacy_mutated
        and bool(record.attestor.authority_name)
        and bool(record.attestor.signature_or_proof_ref)
    )

    if not record.attestor.independent_external_authority:
        warnings.append("attestor.independent_external_authority is False.")

    attested_gates: list[str] = []
    for g in record.gate_attestations:
        if allowed_gate_ids is not None and g.gate_id not in allowed_gate_ids:
            errors.append(f"Unknown gate_id in attestation: {g.gate_id}")
            continue
        if g.status == "ATTESTED_EXTERNALLY":
            if not external_authority_confirmed:
                errors.append(
                    f"Gate {g.gate_id} cannot be ATTESTED_EXTERNALLY without confirmed independent external authority and proof reference."
                )
            elif not g.evidence_ref:
                errors.append(
                    f"Gate {g.gate_id} marked ATTESTED_EXTERNALLY without evidence_ref."
                )
            else:
                attested_gates.append(g.gate_id)

    if "verified" in raw_record and raw_record["verified"] is True:
        errors.append(
            "Input record cannot assert verified=True directly; external verification must remain False unless explicitly attested."
        )

    accepted_structure = len(errors) == 0
    return AttestationEvaluationResult(
        record_id=record.record_id,
        accepted_structure=accepted_structure,
        external_authority_confirmed=external_authority_confirmed,
        attested_gate_ids=tuple(attested_gates),
        record_sha256=record.canonical_digest(),
        errors=tuple(errors),
        warnings=tuple(warnings),
        verified=False,
        epistemic_state="UNKNOWN_UNLESS_EXTERNALLY_ATTESTED",
    )
