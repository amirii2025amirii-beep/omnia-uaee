import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from jarvis.models.gateway import (
    ModelGateway,
    ModelResponse,
    ProviderError,
)


class ModelGatewayTests(unittest.TestCase):

    def setUp(self):
        self.gateway = ModelGateway()
        self.messages = [
            {"role": "user", "content": "سلام OMNIA"}
        ]

    def test_mock_provider(self):
        result = self.gateway.complete(self.messages)
        self.assertIsInstance(result, ModelResponse)
        self.assertEqual(result.provider, "mock")
        self.assertTrue(result.mocked)
        self.assertIn("سلام OMNIA", result.text)

    def test_empty_messages_rejected(self):
        with self.assertRaises(ValueError):
            self.gateway.complete([])

    def test_invalid_role_rejected(self):
        with self.assertRaises(ValueError):
            self.gateway.complete([
                {"role": "system_admin", "content": "test"}
            ])

    def test_unknown_provider_rejected(self):
        with self.assertRaises(ValueError):
            self.gateway.complete(self.messages, provider="unknown")

    def test_openai_requires_key(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ProviderError):
                self.gateway.complete(
                    self.messages,
                    provider="openai",
                    model="test-model"
                )

    def test_anthropic_requires_key(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ProviderError):
                self.gateway.complete(
                    self.messages,
                    provider="anthropic",
                    model="test-model"
                )

    def test_live_provider_requires_model(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-placeholder"}):
            with self.assertRaises(ValueError):
                self.gateway.complete(
                    self.messages,
                    provider="openai"
                )

    def test_openai_success_mocked_sdk(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}):
            sdk = Mock()
            with patch.dict("sys.modules", {"openai": SimpleNamespace(OpenAI=sdk)}):
                sdk.return_value.responses.create.return_value.output_text = (
                    "پاسخ آزمایشی OpenAI"
                )

                result = self.gateway.complete(
                    self.messages,
                    provider="openai",
                    model="test-model",
                    max_output_tokens=128
                )

        self.assertEqual(result.provider, "openai")
        self.assertEqual(result.model, "test-model")
        self.assertEqual(result.text, "پاسخ آزمایشی OpenAI")
        self.assertFalse(result.mocked)
        sdk.return_value.responses.create.assert_called_once()

    def test_anthropic_success_mocked_sdk(self):
        messages = [
            {"role": "system", "content": "تو دستیار OMNIA هستی"},
            {"role": "user", "content": "سلام"}
        ]

        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-key"}):
            sdk = Mock()
            with patch.dict("sys.modules", {"anthropic": SimpleNamespace(Anthropic=sdk)}):
                sdk.return_value.messages.create.return_value.content = [
                    SimpleNamespace(type="text", text="پاسخ آزمایشی Anthropic")
                ]

                result = self.gateway.complete(
                    messages,
                    provider="anthropic",
                    model="test-model",
                    max_tokens=128
                )

        self.assertEqual(result.provider, "anthropic")
        self.assertEqual(result.model, "test-model")
        self.assertEqual(result.text, "پاسخ آزمایشی Anthropic")
        self.assertFalse(result.mocked)

        call_args = sdk.return_value.messages.create.call_args.kwargs
        self.assertEqual(call_args["system"], "تو دستیار OMNIA هستی")
        self.assertEqual(call_args["messages"], [
            {"role": "user", "content": "سلام"}
        ])

    def test_openai_error_is_sanitized(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}):
            sdk = Mock()
            with patch.dict("sys.modules", {"openai": SimpleNamespace(OpenAI=sdk)}):
                sdk.return_value.responses.create.side_effect = RuntimeError(
                    "secret-sensitive-error"
                )

                with self.assertRaises(ProviderError) as caught:
                    self.gateway.complete(
                        self.messages,
                        provider="openai",
                        model="test-model"
                    )

        self.assertNotIn("secret-sensitive-error", str(caught.exception))

    def test_anthropic_error_is_sanitized(self):
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-key"}):
            sdk = Mock()
            with patch.dict("sys.modules", {"anthropic": SimpleNamespace(Anthropic=sdk)}):
                sdk.return_value.messages.create.side_effect = RuntimeError(
                    "secret-sensitive-error"
                )

                with self.assertRaises(ProviderError) as caught:
                    self.gateway.complete(
                        self.messages,
                        provider="anthropic",
                        model="test-model"
                    )

        self.assertNotIn("secret-sensitive-error", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
