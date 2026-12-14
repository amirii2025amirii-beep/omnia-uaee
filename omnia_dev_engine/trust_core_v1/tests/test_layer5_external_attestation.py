from __future__ import annotations

import unittest

from omnia_dev_engine.trust_core_v1.external_attestation import (
    evaluate_external_attestation,
    parse_attestation_record,
)


class TestExternalAttestationLayer5(unittest.TestCase):
    def _base_record(self) -> dict:
        return {
            "record_id": "ATT-EXT-0001",
            "schema_version": "1.0.0",
            "created_at_utc": "2026-12-09T00:00:00+00:00",
            "target_scope": "OMNIA_TRUST_CORE_V1_PHASES_0_28_LAYER_5",
            "reference_checkpoint_sha256": "838bc41da452ec09bbc1b856ef9e69e9740e0d734fdb769a8216f6f4c130525d",
            "attestor": {
                "authority_name": "Independent External Auditor",
                "authority_type": "INDEPENDENT_EXTERNAL_AUDITOR",
                "independent_external_authority": True,
                "signature_or_proof_ref": "sig://external-proof-001",
            },
            "non_self_referential_guarantees": {
                "self_attested": False,
                "model_consensus_used": False,
                "legacy_mutated": False,
            },
            "gate_attestations": [
                {
                    "gate_id": "EXT-GATE-01",
                    "status": "ATTESTED_EXTERNALLY",
                    "evidence_ref": "evidence://digest-check-001",
                    "notes": "External digest verification record",
                }
            ],
        }

    def test_parse_and_canonical_digest_keeps_verified_false(self) -> None:
        raw = self._base_record()
        record, errors = parse_attestation_record(raw)
        self.assertEqual(errors, [])
        self.assertIsNotNone(record)
        assert record is not None
        self.assertFalse(record.verified)
        digest_a = record.canonical_digest()
        digest_b = record.canonical_digest()
        self.assertEqual(digest_a, digest_b)
        self.assertEqual(len(digest_a), 64)

    def test_rejects_self_attestation_and_model_consensus(self) -> None:
        raw = self._base_record()
        raw["non_self_referential_guarantees"]["self_attested"] = True
        raw["non_self_referential_guarantees"]["model_consensus_used"] = True

        res = evaluate_external_attestation(raw)
        self.assertFalse(res.accepted_structure)
        self.assertFalse(res.external_authority_confirmed)
        self.assertFalse(res.verified)
        self.assertIn("Forbidden: self_attested cannot be True.", res.errors)
        self.assertIn("Forbidden: model_consensus_used cannot be True.", res.errors)

    def test_rejects_direct_verified_true_in_input(self) -> None:
        raw = self._base_record()
        raw["verified"] = True

        res = evaluate_external_attestation(raw)
        self.assertFalse(res.accepted_structure)
        self.assertFalse(res.verified)

    def test_sha256_mismatch_is_rejected(self) -> None:
        raw = self._base_record()
        res = evaluate_external_attestation(
            raw,
            expected_checkpoint_sha256="0" * 64,
            allowed_gate_ids={"EXT-GATE-01"},
        )
        self.assertFalse(res.accepted_structure)
        self.assertFalse(res.verified)
        self.assertIn(
            "reference_checkpoint_sha256 does not match expected checkpoint digest.",
            res.errors,
        )

    def test_valid_external_record_still_keeps_verified_false(self) -> None:
        raw = self._base_record()
        res = evaluate_external_attestation(
            raw,
            expected_checkpoint_sha256=raw["reference_checkpoint_sha256"],
            allowed_gate_ids={"EXT-GATE-01"},
        )
        self.assertTrue(res.accepted_structure)
        self.assertTrue(res.external_authority_confirmed)
        self.assertEqual(res.attested_gate_ids, ("EXT-GATE-01",))
        self.assertFalse(res.verified)
        self.assertEqual(res.epistemic_state, "UNKNOWN_UNLESS_EXTERNALLY_ATTESTED")


if __name__ == "__main__":
    unittest.main()
