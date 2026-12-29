# DEPRECATED (OMNIA queue step 055, Phase 94M Phase 2, 2026-12-29):
# jarvis-legacy tree test - kept as-is per docs/OMNIA_LEGACY_TREE_DISPOSITION_20261229.md.
# Gradual merge into omnia_dev_engine is planned (queue step 056). Do NOT extend this file.
import unittest

from jarvis.models.intelligence_fusion import IntelligenceFusionEngine


class IntelligenceFusionTests(unittest.TestCase):

    def setUp(self):
        self.engine = IntelligenceFusionEngine()

    def output(self, model, stance, claim_id="C1", text="Security claim"):
        return {
            "provider": "mock",
            "model": model,
            "claims": [{
                "claim_id": claim_id,
                "text": text,
                "stance": stance,
                "evidence_ids": ["E1"],
            }],
        }

    def test_two_models_consensus(self):
        result = self.engine.fuse([
            self.output("A", "supports"),
            self.output("B", "supports"),
        ])
        self.assertEqual(result.claims[0].status, "MODEL_CONSENSUS_SUPPORT")
        self.assertEqual(result.agreement_count, 1)

    def test_model_disagreement(self):
        result = self.engine.fuse([
            self.output("A", "supports"),
            self.output("B", "contradicts"),
        ])
        self.assertEqual(result.claims[0].status, "CONFLICTED")
        self.assertEqual(result.conflict_count, 1)

    def test_unknown_model_prevents_full_consensus(self):
        result = self.engine.fuse([
            self.output("A", "supports"),
            self.output("B", "unknown"),
        ])
        self.assertEqual(result.claims[0].status, "PARTIAL_AGREEMENT")

    def test_all_unknown(self):
        result = self.engine.fuse([
            self.output("A", "unknown"),
        ])
        self.assertEqual(result.claims[0].status, "UNKNOWN")

    def test_different_claim_text_detected(self):
        result = self.engine.fuse([
            self.output("A", "supports", text="Claim version A"),
            self.output("B", "supports", text="Claim version B"),
        ])
        self.assertEqual(
            result.claims[0].status, "CLAIM_TEXT_DIVERGENCE"
        )

    def test_evidence_ids_preserved(self):
        result = self.engine.fuse([
            self.output("A", "supports"),
            self.output("B", "supports"),
        ])
        self.assertEqual(result.claims[0].evidence_ids, ("E1",))

    def test_consensus_is_not_verification(self):
        result = self.engine.fuse([
            self.output("A", "supports"),
            self.output("B", "supports"),
        ])
        self.assertEqual(
            result.claims[0].verification_status,
            "NOT_INDEPENDENTLY_VERIFIED",
        )

    def test_duplicate_model_rejected(self):
        item = self.output("A", "supports")
        with self.assertRaises(ValueError):
            self.engine.fuse([item, item])

    def test_invalid_stance_rejected(self):
        with self.assertRaises(ValueError):
            self.engine.fuse([
                self.output("A", "maybe"),
            ])

    def test_empty_input_rejected(self):
        with self.assertRaises(ValueError):
            self.engine.fuse([])

    def test_model_limit_enforced(self):
        outputs = [
            self.output("M" + str(i), "supports")
            for i in range(11)
        ]
        with self.assertRaises(ValueError):
            self.engine.fuse(outputs)


if __name__ == "__main__":
    unittest.main()
