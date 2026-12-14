import unittest

from jarvis.models.multi_model_engine import MultiModelEngine


class MultiModelEngineTests(unittest.TestCase):

    def setUp(self):
        self.engine = MultiModelEngine()
        self.messages = [
            {"role": "user", "content": "OMNIA multi-model test"}
        ]

    def test_single_mock_execution(self):
        result = self.engine.execute(
            self.messages,
            [{"provider": "mock"}]
        )
        self.assertEqual(result.status, "SUCCESS")
        self.assertEqual(result.successful, 1)
        self.assertEqual(
            result.agreement,
            "SINGLE_RESPONSE_NOT_COMPARABLE"
        )

    def test_multiple_mock_execution(self):
        result = self.engine.execute(
            self.messages,
            [
                {"provider": "mock", "model": "mock-a"},
                {"provider": "mock", "model": "mock-b"},
            ]
        )
        self.assertEqual(result.status, "SUCCESS")
        self.assertEqual(result.successful, 2)
        self.assertEqual(result.failed, 0)
        self.assertEqual(result.agreement, "EXACT_MATCH")

    def test_live_provider_requires_permission(self):
        result = self.engine.execute(
            self.messages,
            [
                {
                    "provider": "openai",
                    "model": "explicit-model"
                }
            ]
        )
        self.assertEqual(result.status, "FAILED")
        self.assertEqual(result.runs[0].status, "REJECTED")

    def test_unimplemented_provider_rejected(self):
        result = self.engine.execute(
            self.messages,
            [{"provider": "google"}]
        )
        self.assertEqual(result.failed, 1)
        self.assertEqual(result.runs[0].status, "REJECTED")

    def test_empty_targets_rejected(self):
        with self.assertRaises(ValueError):
            self.engine.execute(self.messages, [])

    def test_model_limit_enforced(self):
        targets = [{"provider": "mock"}] * 4
        with self.assertRaises(ValueError):
            self.engine.execute(self.messages, targets)

    def test_unknown_target_field_rejected(self):
        with self.assertRaises(ValueError):
            self.engine.execute(
                self.messages,
                [{"provider": "mock", "shell": True}]
            )

    def test_quantum_not_claimed_connected(self):
        with self.assertRaises(NotImplementedError):
            self.engine.execute(
                self.messages,
                [{"provider": "mock"}],
                task_type="quantum"
            )


if __name__ == "__main__":
    unittest.main()
