from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any


REQUIRED_TOP_LEVEL_FIELDS: dict[str, type] = {
    "record_id": str,
    "schema_version": str,
    "created_at_utc": str,
    "target_scope": str,
    "reference_checkpoint_sha256": str,
    "attestor": dict,
    "non_self_referential_guarantees": dict,
    "gate_attestations": list,
}

REQUIRED_ATTESTOR_FIELDS: dict[str, type] = {
    "authority_name": str,
    "authority_type": str,
    "independent_external_authority": bool,
    "signature_or_proof_ref": str,
}

REQUIRED_GUARANTEE_FIELDS: dict[str, type] = {
    "self_attested": bool,
    "model_consensus_used": bool,
    "legacy_mutated": bool,
}


def build_sample_template(
    reference_sha256: str | None, known_gate_ids: list[str]
) -> dict[str, Any]:
    return {
        "record_id": "ATT-EXT-TEMPLATE-0001",
        "schema_version": "1.0.0",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "target_scope": "OMNIA_TRUST_CORE_V1_PHASES_0_28_LAYER_5",
        "reference_checkpoint_sha256": reference_sha256 or "",
        "attestor": {
            "authority_name": "",
            "authority_type": "INDEPENDENT_EXTERNAL_AUDITOR",
            "independent_external_authority": False,
            "signature_or_proof_ref": "",
        },
        "non_self_referential_guarantees": {
            "self_attested": False,
            "model_consensus_used": False,
            "legacy_mutated": False,
        },
        "gate_attestations": [
            {
                "gate_id": gid,
                "status": "PENDING_EXTERNAL_ATTESTATION",
                "evidence_ref": "",
                "notes": "",
            }
            for gid in known_gate_ids
        ],
        "verified": False,
    }


def validate_record(
    record: Any,
    known_gate_ids: set[str],
    expected_checkpoint_sha256: str | None,
) -> tuple[bool, list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(record, dict):
        return False, ["Record root must be a JSON object."], warnings

    for field, expected_type in REQUIRED_TOP_LEVEL_FIELDS.items():
        if field not in record:
            errors.append(f"Missing required top-level field: {field}")
        elif not isinstance(record[field], expected_type):
            errors.append(
                f"Field '{field}' must be of type {expected_type.__name__}."
            )

    if errors:
        return False, errors, warnings

    if not record["record_id"].strip():
        errors.append("record_id must not be empty.")

    if not record["reference_checkpoint_sha256"].strip():
        warnings.append("reference_checkpoint_sha256 is empty in record.")
    elif (
        expected_checkpoint_sha256
        and record["reference_checkpoint_sha256"].strip() != expected_checkpoint_sha256
    ):
        warnings.append(
            "reference_checkpoint_sha256 differs from current checkpoint status report."
        )

    attestor = record["attestor"]
    for field, expected_type in REQUIRED_ATTESTOR_FIELDS.items():
        if field not in attestor:
            errors.append(f"Missing attestor field: {field}")
        elif not isinstance(attestor[field], expected_type):
            errors.append(
                f"Attestor field '{field}' must be of type {expected_type.__name__}."
            )

    if isinstance(attestor.get("authority_name"), str) and not attestor[
        "authority_name"
    ].strip():
        warnings.append("attestor.authority_name is not populated yet (template state).")

    if attestor.get("independent_external_authority") is not True:
        warnings.append(
            "attestor.independent_external_authority is not True; gate cannot be externally attested."
        )

    if (
        isinstance(attestor.get("signature_or_proof_ref"), str)
        and not attestor["signature_or_proof_ref"].strip()
    ):
        warnings.append("attestor.signature_or_proof_ref is empty.")

    guarantees = record["non_self_referential_guarantees"]
    for field, expected_type in REQUIRED_GUARANTEE_FIELDS.items():
        if field not in guarantees:
            errors.append(f"Missing guarantee field: {field}")
        elif not isinstance(guarantees[field], expected_type):
            errors.append(
                f"Guarantee field '{field}' must be of type {expected_type.__name__}."
            )

    if guarantees.get("self_attested") is True:
        errors.append("Policy violation: self_attested cannot be True.")
    if guarantees.get("model_consensus_used") is True:
        errors.append("Policy violation: model_consensus_used cannot be True.")
    if guarantees.get("legacy_mutated") is True:
        errors.append("Policy violation: legacy_mutated cannot be True.")

    gate_list = record["gate_attestations"]
    seen_gates: list[str] = []
    for idx, item in enumerate(gate_list):
        if not isinstance(item, dict):
            errors.append(f"gate_attestations[{idx}] must be an object.")
            continue
        gid = item.get("gate_id")
        status = item.get("status")
        if not isinstance(gid, str) or not gid.strip():
            errors.append(f"gate_attestations[{idx}] missing valid gate_id.")
            continue
        seen_gates.append(gid)
        if known_gate_ids and gid not in known_gate_ids:
            errors.append(f"gate_attestations[{idx}] has unknown gate_id: {gid}")
        if not isinstance(status, str) or not status.strip():
            errors.append(f"gate_attestations[{idx}] ({gid}) missing valid status.")
        elif status == "ATTESTED_EXTERNALLY":
            if attestor.get("independent_external_authority") is not True:
                errors.append(
                    f"Gate {gid} marked ATTESTED_EXTERNALLY without independent_external_authority=True."
                )
            ev = item.get("evidence_ref", "")
            if not isinstance(ev, str) or not ev.strip():
                errors.append(
                    f"Gate {gid} marked ATTESTED_EXTERNALLY without evidence_ref."
                )

    if known_gate_ids:
        missing_gates = sorted(known_gate_ids - set(seen_gates))
        if missing_gates:
            warnings.append(
                f"Record does not cover all checklist gate_ids; missing: {missing_gates}"
            )

    if "verified" in record and record["verified"] is True:
        errors.append(
            "Structural validator never permits verified=True without external verification workflow."
        )

    structural_valid = len(errors) == 0
    return structural_valid, errors, warnings


def main() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    pkg_dir = repo_root / "omnia_dev_engine" / "trust_core_v1"
    reports_dir = pkg_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    default_template_path = reports_dir / "sample_external_attestation_template.json"
    gates_checklist_path = reports_dir / "layer5_attestation_gates_checklist.json"
    status_report_path = reports_dir / "phases_0_28_status_report.json"

    known_gate_ids: list[str] = []
    if gates_checklist_path.is_file():
        g_data = json.loads(gates_checklist_path.read_text(encoding="utf-8"))
        if isinstance(g_data, dict) and isinstance(g_data.get("gates"), list):
            known_gate_ids = [
                g["gate_id"]
                for g in g_data["gates"]
                if isinstance(g, dict) and isinstance(g.get("gate_id"), str)
            ]

    expected_sha256: str | None = None
    if status_report_path.is_file():
        s_data = json.loads(status_report_path.read_text(encoding="utf-8"))
        if isinstance(s_data, dict):
            arch = s_data.get("checkpoint_archive", {})
            if isinstance(arch, dict) and isinstance(arch.get("sha256"), str):
                expected_sha256 = arch["sha256"]

    if not default_template_path.is_file():
        template_obj = build_sample_template(expected_sha256, known_gate_ids)
        default_template_path.write_text(
            json.dumps(template_obj, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    parser = argparse.ArgumentParser(
        description="Validate structure of an external attestation record (never sets verified=True)."
    )
    parser.add_argument(
        "--record",
        type=Path,
        default=default_template_path,
        help="Path to external attestation JSON record to validate.",
    )
    args = parser.parse_args()

    record_path = args.record if args.record.is_absolute() else (repo_root / args.record)
    if not record_path.is_file():
        raise FileNotFoundError(f"Attestation record not found: {record_path}")

    record_data = json.loads(record_path.read_text(encoding="utf-8"))
    is_valid, errors, warnings = validate_record(
        record_data, set(known_gate_ids), expected_sha256
    )

    out_report_path = reports_dir / "external_attestation_validation_report.json"
    report_payload = {
        "project": "OMNIA",
        "target_layer": "5_External_Intelligence",
        "isolated_package": "omnia_dev_engine/trust_core_v1",
        "preservation_mode": "ADDITIVE_ISOLATED_NON_DESTRUCTIVE",
        "validated_record_path": str(record_path),
        "template_path": str(default_template_path),
        "structural_validation_passed": is_valid,
        "errors": errors,
        "warnings": warnings,
        "verified": False,
        "epistemic_state": "UNKNOWN_UNLESS_EXTERNALLY_ATTESTED",
    }
    out_report_path.write_text(
        json.dumps(report_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(
        json.dumps(
            {
                "validation_report": out_report_path.relative_to(repo_root).as_posix(),
                "template_file": default_template_path.relative_to(repo_root).as_posix(),
                "validated_record": str(record_path),
                "structural_validation_passed": is_valid,
                "error_count": len(errors),
                "warning_count": len(warnings),
                "errors": errors,
                "warnings": warnings,
                "verified": False,
            },
            ensure_ascii=False,
            indent=2,
        )
    )

    if not is_valid:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
