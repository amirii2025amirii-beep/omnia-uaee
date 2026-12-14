import unittest

from omnia_dev_engine.trust_core_v1.model_provider import (
    HTTPJsonExecutor,
    ProviderDescriptor,
    ProviderRegistry,
    SimulatedProviderHandler,
)
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY = b"model-provider-test-key-0000000000000"[:32]


class TestProviderRegistry(unittest.TestCase):
    def test_register_and_get(self):
        reg = ProviderRegistry()
        reg.register(ProviderDescriptor(
            provider_id="mistral", kind="HTTP_JSON", model="mistral-small",
            endpoint="https://api.mistral.ai/v1/chat/completions",
        ))
        self.assertEqual(reg.get("mistral").model, "mistral-small")

    def test_duplicate_rejected(self):
        reg = ProviderRegistry()
        d = ProviderDescriptor(provider_id="x", kind="SIMULATED", model="m", endpoint="sim://x")
        reg.register(d)
        with self.assertRaises(ValueError):
            reg.register(d)

    def test_http_requires_https(self):
        with self.assertRaises(ValueError):
            ProviderDescriptor(
                provider_id="insecure", kind="HTTP_JSON", model="m",
                endpoint="http://api.example.com/v1",
            )


class TestHTTPJsonExecutor(unittest.TestCase):
    def _executor(self) -> HTTPJsonExecutor:
        return HTTPJsonExecutor(allowed_hosts=("api.mistral.ai",))

    def test_non_https_rejected(self):
        with self.assertRaises(ValueError) as ctx:
            self._executor()({"url": "http://api.mistral.ai/v1", "payload": {}, "api_key_env": "K"})
        self.assertIn("HTTPS_REQUIRED", str(ctx.exception))

    def test_non_allowlisted_host_rejected(self):
        with self.assertRaises(ValueError) as ctx:
            self._executor()({"url": "https://evil.example.com/v1", "payload": {}, "api_key_env": "K"})
        self.assertIn("HOST_NOT_ALLOWED", str(ctx.exception))

    def test_missing_key_fails_closed(self):
        with self.assertRaises(ValueError) as ctx:
            self._executor()({
                "url": "https://api.mistral.ai/v1/chat/completions",
                "payload": {"a": 1},
                "api_key_env": "OMNIA_DEFINITELY_UNSET_KEY_XYZ",
            })
        self.assertIn("API_KEY_MISSING", str(ctx.exception))

    def test_key_env_required(self):
        with self.assertRaises(ValueError) as ctx:
            self._executor()({"url": "https://api.mistral.ai/v1", "payload": {}})
        self.assertIn("API_KEY_ENV_REQUIRED", str(ctx.exception))


class TestSimulatedProviderViaGovernedRuntime(unittest.TestCase):
    def test_model_call_is_governed_and_signed(self):
        rt = GovernedRuntime(signing_key=KEY)
        rt.add_rule(PolicyRule(
            rule_id="ALLOW-MODEL", action_type="MODEL:simulated", risk_level="LOW",
            verdict="ALLOW", allowed_scopes=(), description="allow simulated model",
        ))
        rt.register_executor("HTTP", SimulatedProviderHandler(model="simulated-v1"))
        rec = rt.execute(
            execution_id="mdl-1", subject_id="agent-1", action_type="MODEL:simulated",
            scope="model:invoke", risk_level="LOW", executor_kind="HTTP",
            arguments={"prompt": "hello omnia"},
        )
        self.assertEqual(rec.status, "EXECUTED")
        audit = rt.audit()
        self.assertTrue(audit["chain_valid"])
        self.assertTrue(audit["signatures_valid"])
        rt.close()

    def test_unapproved_model_action_blocked(self):
        rt = GovernedRuntime(signing_key=KEY)
        rt.register_executor("HTTP", SimulatedProviderHandler())
        rec = rt.execute(
            execution_id="mdl-2", subject_id="agent-1", action_type="MODEL:unknown",
            scope="model:invoke", risk_level="LOW", executor_kind="HTTP",
            arguments={"prompt": "hi"},
        )
        self.assertEqual(rec.status, "BLOCKED_BY_GATE")
        rt.close()


if __name__ == "__main__":
    unittest.main()
