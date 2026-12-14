import unittest

from omnia_dev_engine.trust_core_v1.attestation_contract_v2 import (
    REQUIRED_GATE_IDS,
    validate_attestation_contract,
)


CHECKPOINT = "a" * 64


def valid_record():
    return {
        "record_id": "ATT-TEST-001",
        "schema_version": "2.0.0",
        "created_at_utc": "2026-12-10T12:00:00+00:00",
        "target_scope": "OMNIA_TRUST_CORE_V1_PHASES_0_28_LAYER_5",
        "reference_checkpoint_sha256": CHECKPOINT,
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
                "gate_id": gate_id,
                "status": "PENDING_EXTERNAL_ATTESTATION",
                "evidence_ref": "",
            }
            for gate_id in sorted(REQUIRED_GATE_IDS)
        ],
        "verified": False,
    }


class TestAttestationContractV2(unittest.TestCase):

    def test_valid_pending_record(self):
        result = validate_attestation_contract(
            valid_record(), CHECKPOINT
        )
        self.assertTrue(result["valid"])
        self.assertFalse(result["verified"])

    def test_missing_gate_rejected(self):
        record = valid_record()
        record["gate_attestations"].pop()

        result = validate_attestation_contract(record, CHECKPOINT)
        self.assertFalse(result["valid"])
        self.assertTrue(
            any(error.startswith("MISSING_GATE:") for error in result["errors"])
        )

    def test_duplicate_gate_rejected(self):
        record = valid_record()
        record["gate_attestations"].append(
            record["gate_attestations"][0].copy()
        )

        result = validate_attestation_contract(record, CHECKPOINT)
        self.assertFalse(result["valid"])
        self.assertTrue(
            any(error.startswith("DUPLICATE_GATE:") for error in result["errors"])
        )

    def test_unknown_gate_rejected(self):
        record = valid_record()
        record["gate_attestations"][0]["gate_id"] = "EXT-GATE-99"

        result = validate_attestation_contract(record, CHECKPOINT)
        self.assertFalse(result["valid"])

    def test_checkpoint_mismatch_rejected(self):
        record = valid_record()
        record["reference_checkpoint_sha256"] = "b" * 64

        result = validate_attestation_contract(record, CHECKPOINT)
        self.assertFalse(result["valid"])
        self.assertIn("CHECKPOINT_SHA256_MISMATCH", result["errors"])

    def test_verified_true_rejected(self):
        record = valid_record()
        record["verified"] = True

        result = validate_attestation_contract(record, CHECKPOINT)
        self.assertFalse(result["valid"])

    def test_self_attestation_rejected(self):
        record = valid_record()
        record["non_self_referential_guarantees"]["self_attested"] = True

        result = validate_attestation_contract(record, CHECKPOINT)
        self.assertFalse(result["valid"])

    def test_model_consensus_rejected(self):
        record = valid_record()
        record["non_self_referential_guarantees"]["model_consensus_used"] = True

        result = validate_attestation_contract(record, CHECKPOINT)
        self.assertFalse(result["valid"])

    def test_invalid_status_rejected(self):
        record = valid_record()
        record["gate_attestations"][0]["status"] = "VERIFIED"

        result = validate_attestation_contract(record, CHECKPOINT)
        self.assertFalse(result["valid"])

    def test_attested_gate_requires_evidence(self):
        record = valid_record()
        record["gate_attestations"][0]["status"] = "ATTESTED_EXTERNALLY"

        result = validate_attestation_contract(record, CHECKPOINT)
        self.assertFalse(result["valid"])
        self.assertIn(
            "INDEPENDENT_AUTHORITY_REQUIRED",
            result["errors"],
        )

    def test_naive_timestamp_rejected(self):
        record = valid_record()
        record["created_at_utc"] = "2026-12-10T12:00:00"

        result = validate_attestation_contract(record, CHECKPOINT)
        self.assertFalse(result["valid"])

    def test_invalid_root_rejected(self):
        result = validate_attestation_contract([], CHECKPOINT)
        self.assertFalse(result["valid"])


if __name__ == "__main__":
    unittest.main()
