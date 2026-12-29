# DEPRECATED (OMNIA queue step 055, Phase 94M Phase 2, 2026-12-29):
# jarvis-legacy tree test - kept as-is per docs/OMNIA_LEGACY_TREE_DISPOSITION_20261229.md.
# Gradual merge into omnia_dev_engine is planned (queue step 056). Do NOT extend this file.
import unittest
from unittest.mock import Mock

from jarvis.trust.evidence_evaluator_v1_1 import (
    EvaluationPolicy,
    RegistryEvidenceEvaluator,
)
from jarvis.trust.claim_engine_v1 import EpistemicStatus


class EvidenceEvaluatorV11Tests(unittest.TestCase):
    def setUp(self):
        self.registry = Mock()
        self.evaluator = RegistryEvidenceEvaluator(self.registry)

    def evaluate(self, records, links, as_of="2026-12-08T12:00:00+00:00"):
        self.registry.get_links_for_claim.return_value = links
        self.registry.get_evidence.side_effect = lambda eid: records.get(eid)
        return self.evaluator.evaluate_claim(
            "claim-1", EvaluationPolicy(as_of=as_of)
        )

    def test_no_links_preserves_unknown(self):
        result = self.evaluate({}, [])
        self.assertEqual(result.recommended_status, EpistemicStatus.UNKNOWN)

    def test_future_evidence_is_excluded(self):
        result = self.evaluate(
            {"e1": {
                "evidence_id": "e1",
                "lifecycle_state": "REGISTERED",
                "valid_from": "2026-12-09T00:00:00+00:00",
                "valid_until": None,
                "metadata_json": "{}",
            }},
            [{"evidence_id": "e1", "stance": "SUPPORTS"}],
        )
        self.assertEqual(result.recommended_status, EpistemicStatus.UNKNOWN)
        self.assertIn(("e1", "NOT_YET_VALID"), result.exclusion_reasons)

    def test_expired_evidence_produces_stale(self):
        result = self.evaluate(
            {"e1": {
                "evidence_id": "e1",
                "lifecycle_state": "REGISTERED",
                "valid_from": None,
                "valid_until": "2026-12-01T00:00:00+00:00",
                "metadata_json": "{}",
            }},
            [{"evidence_id": "e1", "stance": "SUPPORTS"}],
        )
        self.assertEqual(result.recommended_status, EpistemicStatus.STALE)

    def test_superseded_evidence_is_not_directional(self):
        result = self.evaluate(
            {"e1": {
                "evidence_id": "e1",
                "lifecycle_state": "SUPERSEDED",
                "valid_from": None,
                "valid_until": None,
                "metadata_json": "{}",
            }},
            [{"evidence_id": "e1", "stance": "SUPPORTS"}],
        )
        self.assertEqual(result.recommended_status, EpistemicStatus.UNKNOWN)

    def test_retracted_evidence_is_excluded(self):
        result = self.evaluate(
            {"e1": {
                "evidence_id": "e1",
                "lifecycle_state": "RETRACTED",
                "valid_from": None,
                "valid_until": None,
                "metadata_json": "{}",
            }},
            [{"evidence_id": "e1", "stance": "SUPPORTS"}],
        )
        self.assertEqual(result.recommended_status, EpistemicStatus.UNKNOWN)
        self.assertIn(("e1", "RETRACTED"), result.exclusion_reasons)

    def test_support_and_contradiction_conflict(self):
        records = {
            eid: {
                "evidence_id": eid,
                "lifecycle_state": "REGISTERED",
                "valid_from": None,
                "valid_until": None,
                "metadata_json": "{}",
            }
            for eid in ("e1", "e2")
        }
        result = self.evaluate(
            records,
            [
                {"evidence_id": "e1", "stance": "SUPPORTS"},
                {"evidence_id": "e2", "stance": "CONTRADICTS"},
            ],
        )
        self.assertEqual(result.recommended_status, EpistemicStatus.CONFLICTED)

    def test_verified_is_never_recommended(self):
        result = self.evaluate({}, [])
        self.assertNotEqual(result.recommended_status, EpistemicStatus.VERIFIED)

    def test_hash_order_is_reproducible(self):
        records = {
            eid: {
                "evidence_id": eid,
                "lifecycle_state": "REGISTERED",
                "valid_from": None,
                "valid_until": None,
                "metadata_json": "{}",
            }
            for eid in ("e1", "e2")
        }
        links = [
            {"evidence_id": "e1", "stance": "SUPPORTS"},
            {"evidence_id": "e2", "stance": "SUPPORTS"},
        ]
        first = self.evaluate(records, links)
        second = self.evaluate(records, links)
        self.assertEqual(first.evidence_order_digest, second.evidence_order_digest)


if __name__ == "__main__":
    unittest.main()
