import unittest

from omnia_dev_engine.trust_core_v1.model_gateway import GovernedModelGateway
from omnia_dev_engine.trust_core_v1.model_provider import ProviderDescriptor
from omnia_dev_engine.trust_core_v1.response_adapter import (
    extract_openai_text,
    normalize_http_output,
)
from omnia_dev_engine.trust_core_v1.response_evaluator import ModelResponse
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY = b"response-adapter-test-key-00000000000000"[:32]


class TestExtractOpenAIText(unittest.TestCase):
    def test_extracts_chat_message_content(self) -> None:
        raw = {"choices": [{"message": {"role": "assistant", "content": "سلام"}}]}
        self.assertEqual(extract_openai_text(raw), "سلام")

    def test_falls_back_to_legacy_text_field(self) -> None:
        raw = {"choices": [{"text": "legacy"}]}
        self.assertEqual(extract_openai_text(raw), "legacy")

    def test_rejects_malformed_responses(self) -> None:
        for bad in (None, "text", {}, {"choices": []}, {"choices": ["x"]}, {"choices": [{"message": {}}]}):
            with self.assertRaises(ValueError):
                extract_openai_text(bad)

    def test_normalize_wraps_raw(self) -> None:
        raw = {"choices": [{"message": {"content": "ok"}}]}
        out = normalize_http_output(raw)
        self.assertEqual(out["text"], "ok")
        self.assertIs(out["raw"], raw)


class FakeHTTPExecutor:
    def add_allowed_host(self, host: str) -> None:
        pass

    def __call__(self, arguments: dict) -> dict:
        return {"choices": [{"message": {"role": "assistant", "content": "پاسخِ هم‌کار"}}]}


class TestGatewayNormalization(unittest.TestCase):
    def test_real_shape_response_flows_to_model_response(self) -> None:
        rt = GovernedRuntime(signing_key=KEY)
        gw = GovernedModelGateway(runtime=rt)
        gw._http = FakeHTTPExecutor()
        gw.register_provider(ProviderDescriptor(
            provider_id="fake-http", kind="HTTP_JSON", model="fake-1",
            endpoint="https://api.example.com/v1/chat/completions",
            api_key_env="SOME_KEY_ENV",
        ), allow=True)
        result = gw.complete(
            execution_id="real-1", subject_id="agent-1", provider_id="fake-http",
            prompt="سلام امونیا",
        )
        self.assertEqual(result["status"], "EXECUTED")
        self.assertEqual(result["output"]["text"], "پاسخِ هم‌کار")
        response = ModelResponse.from_gateway_result("fake-http", result)
        self.assertEqual(response.text, "پاسخِ هم‌کار")
        audit = rt.audit()
        self.assertTrue(audit["chain_valid"])
        self.assertTrue(audit["signatures_valid"])
        rt.close()


if __name__ == "__main__":
    unittest.main()
