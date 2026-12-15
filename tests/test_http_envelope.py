import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from omnia_dev_engine.trust_core_v1.execution_broker import ExecutionReceipt
from omnia_dev_engine.trust_core_v1.ledger_store import SQLiteLedger
from omnia_dev_engine.trust_core_v1.model_gateway import GovernedModelGateway
from omnia_dev_engine.trust_core_v1.model_provider import ProviderDescriptor
from omnia_dev_engine.trust_core_v1.response_adapter import unwrap_http_envelope
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY = b"http-envelope-test-key-0000000000000000"[:32]
FIXED_TS = "2026-01-01T00:00:00+00:00"


class TestUnwrapHttpEnvelope(unittest.TestCase):
    def test_passes_through_plain_responses(self) -> None:
        raw = {"choices": [{"message": {"content": "ok"}}]}
        self.assertIs(unwrap_http_envelope(raw), raw)

    def test_unwraps_success_envelope(self) -> None:
        raw = {"status_code": 200, "body": json.dumps({"choices": [{"message": {"content": "سلام"}}]})}
        out = unwrap_http_envelope(raw)
        self.assertEqual(out["choices"][0]["message"]["content"], "سلام")

    def test_rejects_non_2xx(self) -> None:
        raw = {"status_code": 402, "body": json.dumps({"message": "no budget"})}
        with self.assertRaises(ValueError) as ctx:
            unwrap_http_envelope(raw)
        self.assertIn("HTTP_NON_2XX:402", str(ctx.exception))

    def test_rejects_non_json_body(self) -> None:
        raw = {"status_code": 200, "body": "<html>oops</html>"}
        with self.assertRaises(ValueError) as ctx:
            unwrap_http_envelope(raw)
        self.assertIn("HTTP_BODY_NOT_JSON", str(ctx.exception))

    def test_rejects_malformed_envelope(self) -> None:
        with self.assertRaises(ValueError):
            unwrap_http_envelope({"status_code": "200", "body": "{}"})
        with self.assertRaises(ValueError):
            unwrap_http_envelope({"status_code": 200, "body": 5})


class FakeEnvelopeHTTPExecutor:
    def __init__(self, status_code: int, payload: dict | str) -> None:
        self._status = status_code
        self._payload = payload

    def add_allowed_host(self, host: str) -> None:
        pass

    def __call__(self, arguments: dict) -> dict:
        body = self._payload if isinstance(self._payload, str) else json.dumps(self._payload)
        return {"status_code": self._status, "body": body, "truncated": False}


class TestGatewayEnvelopeFlow(unittest.TestCase):
    def _gateway(self, executor: FakeEnvelopeHTTPExecutor) -> GovernedModelGateway:
        rt = GovernedRuntime(signing_key=KEY)
        self.addCleanup(rt.close)
        gw = GovernedModelGateway(runtime=rt)
        gw._http = executor
        gw.register_provider(ProviderDescriptor(
            provider_id="env-http", kind="HTTP_JSON", model="m1",
            endpoint="https://api.example.com/v1/chat/completions",
            api_key_env="SOME_KEY_ENV",
        ), allow=True)
        return gw

    def test_success_envelope_flows_to_text(self) -> None:
        gw = self._gateway(FakeEnvelopeHTTPExecutor(200, {"choices": [{"message": {"content": "پاسخ"}}]}))
        result = gw.complete(execution_id="env-1", subject_id="agent-1", provider_id="env-http", prompt="p")
        self.assertEqual(result["status"], "EXECUTED")
        self.assertEqual(result["output"]["text"], "پاسخ")

    def test_billing_error_fails_closed_with_diagnosis(self) -> None:
        gw = self._gateway(FakeEnvelopeHTTPExecutor(402, {"message": "You need a subscription to access this API."}))
        result = gw.complete(execution_id="env-2", subject_id="agent-1", provider_id="env-http", prompt="p")
        self.assertEqual(result["status"], "EXECUTION_FAILED")
        self.assertIn("HTTP_NON_2XX:402", result["error_note"])
        self.assertIn("subscription", result["error_note"])
        self.assertTrue(gw.runtime.audit()["chain_valid"])


class TestTolerantRehydration(unittest.TestCase):
    def test_broken_persisted_chain_does_not_crash_runtime(self) -> None:
        base = dict(executor_kind="SIMULATED", status="EXECUTION_FAILED",
                    requested_at=FIXED_TS, input_digest="d" * 64, error_note="x")
        rec1 = ExecutionReceipt(execution_id="x1", authorization_id="a1", prev_receipt_hash="", **base)
        rec2 = ExecutionReceipt(execution_id="x2", authorization_id="a2", prev_receipt_hash="wrong", **base)
        with patch.object(SQLiteLedger, "load_receipts", return_value=[rec1, rec2]):
            rt = GovernedRuntime(signing_key=KEY)
        self.assertFalse(rt.chain_rehydrated)
        self.assertTrue(rt.audit()["ledger_readable"])
        rt.close()


if __name__ == "__main__":
    unittest.main()
