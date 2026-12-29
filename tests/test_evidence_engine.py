# DEPRECATED (OMNIA queue step 055, Phase 94M Phase 2, 2026-12-29):
# jarvis-legacy tree test - kept as-is per docs/OMNIA_LEGACY_TREE_DISPOSITION_20261229.md.
# Gradual merge into omnia_dev_engine is planned (queue step 056). Do NOT extend this file.
import unittest

from jarvis.models.evidence_engine import EvidenceEngine


class EvidenceEngineTests(unittest.TestCase):

    def setUp(self):
        self.engine = EvidenceEngine()
        self.claim = "Example security claim"

    def evidence(self, evidence_id, relation, group):
        return {
            "evidence_id": evidence_id,
            "source": "test-source-" + evidence_id,
            "excerpt": "Example evidence excerpt",
            "relation": relation,
            "independence_group": group,
        }

    def test_no_evidence_is_unknown(self):
        result = self.engine.assess(self.claim, [])
        self.assertEqual(result.status, "UNKNOWN")

    def test_supporting_evidence(self):
        result = self.engine.assess(
            self.claim,
            [self.evidence("E1", "supports", "G1")]
        )
        self.assertEqual(result.status, "SUPPORTED")
        self.assertEqual(result.supporting, 1)

    def test_contradicting_evidence(self):
        result = self.engine.assess(
            self.claim,
            [self.evidence("E1", "contradicts", "G1")]
        )
        self.assertEqual(result.status, "CONTRADICTED")

    def test_conflicting_evidence(self):
        result = self.engine.assess(
            self.claim,
            [
                self.evidence("E1", "supports", "G1"),
                self.evidence("E2", "contradicts", "G2"),
            ]
        )
        self.assertEqual(result.status, "CONFLICTED")

    def test_independence_groups_counted(self):
        result = self.engine.assess(
            self.claim,
            [
                self.evidence("E1", "supports", "G1"),
                self.evidence("E2", "supports", "G1"),
                self.evidence("E3", "supports", "G2"),
            ]
        )
        self.assertEqual(result.independent_sources, 2)

    def test_duplicate_evidence_rejected(self):
        item = self.evidence("E1", "supports", "G1")
        with self.assertRaises(ValueError):
            self.engine.assess(self.claim, [item, item])

    def test_invalid_relation_rejected(self):
        with self.assertRaises(ValueError):
            self.engine.assess(
                self.claim,
                [self.evidence("E1", "unknown", "G1")]
            )

    def test_empty_claim_rejected(self):
        with self.assertRaises(ValueError):
            self.engine.assess("", [])

    def test_verification_is_never_assumed(self):
        result = self.engine.assess(
            self.claim,
            [self.evidence("E1", "supports", "G1")]
        )
        self.assertEqual(
            result.verification_status,
            "NOT_INDEPENDENTLY_VERIFIED"
        )


if __name__ == "__main__":
    unittest.main()
