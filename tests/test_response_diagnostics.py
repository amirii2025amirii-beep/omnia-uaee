import tempfile
import unittest
from pathlib import Path

from omnia_dev_engine.trust_core_v1.model_gateway import GovernedModelGateway
from omnia_dev_engine.trust_core_v1.model_provider import ProviderDescriptor
from omnia_dev_engine.trust_core_v1.response_adapter import sanitize_snippet
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY = b"response-diagnostics-key-00000000000000"[:32]


class TestSanitizeSnippet(unittest.TestCase):
    def test_caps_length_and_flattens_newlines(self) -> None:
        text = sanitize_snippet({"a": ["x" * 500], "b": "line1\nline2"})
        self.assertLessEqual(len(text), 210)
        self.assertNotIn("\n", text)

    def test_redacts_bearer_tokens(self) -> None:
        text = sanitize_snippet({"error": "Bearer abc123 leaked"})
        self.assertIn("[REDACTED]", text)
        self.assertNotIn("abc123", text)

    def test_handles_non_json_raw(self) -> None:
        text = sanitize_snippet("<html>boom</html>")
        self.assertIn("boom", text)


class FakeErrorHTTPExecutor:
    def add_allowed_host(self, host: str) -> None:
        pass

    def __call__(self, arguments: dict) -> dict:
        return {"message": "Unauthorized", "type": "unauthorized"}


class TestGatewayBodySnippet(unittest.TestCase):
    def test_error_body_surfaces_in_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt = GovernedRuntime(db_path=str(Path(d) / "ledger.sqlite3"), signing_key=KEY)
            gw = GovernedModelGateway(runtime=rt)
            gw._http = FakeErrorHTTPExecutor()
            gw.register_provider(ProviderDescriptor(
                provider_id="err-http", kind="HTTP_JSON", model="m1",
                endpoint="https://api.example.com/v1/chat/completions",
                api_key_env="SOME_KEY_ENV",
            ), allow=True)
            result = gw.complete(
                execution_id="diag-1", subject_id="agent-1", provider_id="err-http",
                prompt="p",
            )
            self.assertEqual(result["status"], "EXECUTION_FAILED")
            self.assertIn("RESPONSE_NO_CHOICES", result["error_note"])
            self.assertIn("Unauthorized", result["error_note"])
            self.assertTrue(rt.audit()["chain_valid"])
            rt.close()


if __name__ == "__main__":
    unittest.main()
