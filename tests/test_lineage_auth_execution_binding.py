from __future__ import annotations

import hashlib

from omnia_dev_engine.trust_core_v1.lineage_audit_hook import (
    attach_lineage_summary_to_bundle,
)


def main() -> None:
    base_bundle = {
        "bundle_id": "bnd-01",
        "mission_id": "m-audit-01",
        "orchestration": {"envelope_sha256_list": ["1" * 64]},
        "bundle_sha256": "0" * 64,
    }

    b_denied = attach_lineage_summary_to_bundle(
        bundle=base_bundle,
        mission_id="m-audit-01",
        attestation_gate_sha256="2" * 64,
        authorization_decision_sha256=hashlib.sha256(b"auth-denied").hexdigest(),
        execution_outcome="BLOCKED",
        execution_sha256=hashlib.sha256(b"exec-blocked").hexdigest(),
    )

    b_allowed = attach_lineage_summary_to_bundle(
        bundle=base_bundle,
        mission_id="m-audit-01",
        attestation_gate_sha256="2" * 64,
        authorization_decision_sha256=hashlib.sha256(b"auth-authorized").hexdigest(),
        execution_outcome="EXECUTED",
        execution_sha256=hashlib.sha256(b"exec-completed").hexdigest(),
    )

    lin_denied = b_denied["governance_lineage"]
    lin_allowed = b_allowed["governance_lineage"]

    assert lin_denied["verified"] is False
    assert lin_allowed["verified"] is False
    assert (
        lin_denied["authorization_decision_sha256"]
        != lin_allowed["authorization_decision_sha256"]
    )
    assert lin_denied["execution_outcome"] == "BLOCKED"
    assert lin_allowed["execution_outcome"] == "EXECUTED"
    assert lin_denied["execution_sha256"] != lin_allowed["execution_sha256"]
    assert lin_denied["lineage_sha256"] != lin_allowed["lineage_sha256"]
    assert b_denied["bundle_sha256"] != b_allowed["bundle_sha256"]

    b_allowed_repeat = attach_lineage_summary_to_bundle(
        bundle=base_bundle,
        mission_id="m-audit-01",
        attestation_gate_sha256="2" * 64,
        authorization_decision_sha256=hashlib.sha256(b"auth-authorized").hexdigest(),
        execution_outcome="EXECUTED",
        execution_sha256=hashlib.sha256(b"exec-completed").hexdigest(),
    )
    assert (
        b_allowed_repeat["governance_lineage"]["lineage_sha256"]
        == lin_allowed["lineage_sha256"]
    )
    assert b_allowed_repeat["bundle_sha256"] == b_allowed["bundle_sha256"]

    print("OK: lineage authorization and execution binding verified.")


if __name__ == "__main__":
    main()
