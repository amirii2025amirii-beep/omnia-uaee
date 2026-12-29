# DEPRECATED (OMNIA queue step 055, Phase 94M Phase 2, 2026-12-29):
# jarvis-legacy tree test - kept as-is per docs/OMNIA_LEGACY_TREE_DISPOSITION_20261229.md.
# Gradual merge into omnia_dev_engine is planned (queue step 056). Do NOT extend this file.
import unittest

from jarvis.models.cognitive_orchestrator import CognitiveOrchestrator


class CognitiveOrchestratorTests(unittest.TestCase):

    def setUp(self):
        self.engine = CognitiveOrchestrator()
        self.messages = [
            {"role": "user", "content": "OMNIA cognitive test"}
        ]
        self.targets = [
            {"provider": "mock", "model": "model-a"},
            {"provider": "mock", "model": "model-b"},
        ]

    def claims(self, second_stance="supports"):
        return [
            {
                "provider": "mock",
                "model": "model-a",
                "claims": [{
                    "claim_id": "C1",
                    "text": "Example claim",
                    "stance": "supports",
                    "evidence_ids": ["E1"],
                }],
            },
            {
                "provider": "mock",
                "model": "model-b",
                "claims": [{
                    "claim_id": "C1",
                    "text": "Example claim",
                    "stance": second_stance,
                    "evidence_ids": ["E2"],
                }],
            },
        ]

    def evidence(self):
        return {
            "C1": [{
                "evidence_id": "E1",
                "source": "test-source",
                "excerpt": "Example evidence",
                "relation": "supports",
                "independence_group": "G1",
            }]
        }

    def test_complete_pipeline(self):
        result = self.engine.run(
            self.messages,
            self.targets,
            self.claims(),
            self.evidence(),
        )
        self.assertEqual(result.status, "COMPLETED")
        self.assertEqual(len(result.assessments), 1)
        self.assertEqual(result.assessments[0].status, "SUPPORTED")

    def test_model_disagreement_preserved(self):
        result = self.engine.run(
            self.messages,
            self.targets,
            self.claims("contradicts"),
            self.evidence(),
        )
        self.assertEqual(result.fusion.claims[0].status, "CONFLICTED")

    def test_evidence_not_verified_automatically(self):
        result = self.engine.run(
            self.messages,
            self.targets,
            self.claims(),
            self.evidence(),
        )
        self.assertEqual(
            result.assessments[0].verification_status,
            "NOT_INDEPENDENTLY_VERIFIED",
        )

    def test_empty_structured_claims(self):
        result = self.engine.run(
            self.messages,
            self.targets,
            [],
        )
        self.assertEqual(
            result.status,
            "STRUCTURED_CLAIMS_NOT_AVAILABLE",
        )

    def test_invalid_claim_container(self):
        with self.assertRaises(ValueError):
            self.engine.run(
                self.messages,
                self.targets,
                {},
            )

    def test_invalid_evidence_map(self):
        with self.assertRaises(ValueError):
            self.engine.run(
                self.messages,
                self.targets,
                self.claims(),
                [],
            )

    def test_only_successful_models_are_fused(self):
        result = self.engine.run(
            self.messages,
            self.targets,
            self.claims(),
        )
        self.assertEqual(result.fusion.model_count, 2)

    def test_audit_records_pipeline(self):
        result = self.engine.run(
            self.messages,
            self.targets,
            self.claims(),
            self.evidence(),
        )
        self.assertTrue(result.audit)
        self.assertIn("C1:", result.audit[0])


if __name__ == "__main__":
    unittest.main()
