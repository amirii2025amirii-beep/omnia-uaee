# DEPRECATED (OMNIA queue step 055, Phase 94M Phase 2, 2026-12-29):
# jarvis-legacy tree test - kept as-is per docs/OMNIA_LEGACY_TREE_DISPOSITION_20261229.md.
# Gradual merge into omnia_dev_engine is planned (queue step 056). Do NOT extend this file.
import unittest

from jarvis.models.execution_engine import ExecutionEngine


class ExecutionEngineTests(unittest.TestCase):

    def setUp(self):
        self.engine = ExecutionEngine()
        self.messages = [
            {"role": "user", "content": "Test OMNIA execution"}
        ]

    def test_default_execution_uses_mock(self):
        result = self.engine.execute(self.messages)
        self.assertEqual(result.status, "SUCCESS")
        self.assertEqual(result.decision.provider, "mock")
        self.assertTrue(result.mocked)
        self.assertIn("Test OMNIA execution", result.text)

    def test_explicit_mock_model(self):
        result = self.engine.execute(
            self.messages,
            provider="mock",
            model="mock-test-v2"
        )
        self.assertEqual(result.decision.model, "mock-test-v2")
        self.assertEqual(result.status, "SUCCESS")

    def test_live_provider_requires_permission(self):
        with self.assertRaises(PermissionError):
            self.engine.execute(
                self.messages,
                provider="openai",
                model="explicit-model"
            )

    def test_unimplemented_provider_rejected(self):
        with self.assertRaises(ValueError):
            self.engine.execute(
                self.messages,
                provider="google"
            )

    def test_quantum_execution_rejected(self):
        with self.assertRaises(NotImplementedError):
            self.engine.execute(
                self.messages,
                task_type="quantum"
            )

    def test_invalid_messages_return_failure(self):
        result = self.engine.execute([])
        self.assertEqual(result.status, "FAILED")
        self.assertEqual(result.error_type, "ValueError")
        self.assertIsNone(result.text)


if __name__ == "__main__":
    unittest.main()
