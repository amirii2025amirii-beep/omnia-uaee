import unittest

from omnia_dev_engine.trust_core_v1.model_gateway import GovernedModelGateway
from omnia_dev_engine.trust_core_v1.model_provider import ProviderDescriptor
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY = b"model-gateway-test-key-00000000000000"[:32]


def _runtime() -> GovernedRuntime:
    return GovernedRuntime(signing_key=KEY)


class TestGovernedModelGateway(unittest.TestCase):
    def test_simulated_provider_end_to_end(self):
        rt = _runtime()
        gw = GovernedModelGateway(runtime=rt)
        gw.register_provider(ProviderDescriptor(
            provider_id="sim", kind="SIMULATED", model="sim-v1", endpoint="sim://local",
        ), allow=True)
        result = gw.complete(
            execution_id="gw-1", subject_id="agent-1", provider_id="sim",
            prompt="سلام امونیا",
        )
        self.assertEqual(result["status"], "EXECUTED")
        self.assertIn("simulated", result["output"]["text"])
        audit = rt.audit()
        self.assertTrue(audit["chain_valid"])
        self.assertTrue(audit["signatures_valid"])
        rt.close()

    def test_unallowed_provider_blocked(self):
        rt = _runtime()
        gw = GovernedModelGateway(runtime=rt)
        gw.register_provider(ProviderDescriptor(
            provider_id="sim2", kind="SIMULATED", model="sim-v2", endpoint="sim://local",
        ), allow=False)
        result = gw.complete(
            execution_id="gw-2", subject_id="agent-1", provider_id="sim2",
            prompt="hi",
        )
        self.assertEqual(result["status"], "BLOCKED_BY_GATE")
        rt.close()

    def test_http_provider_without_key_fails_closed(self):
        rt = _runtime()
        gw = GovernedModelGateway(runtime=rt)
        gw.register_provider(ProviderDescriptor(
            provider_id="mistral", kind="HTTP_JSON", model="mistral-small",
            endpoint="https://api.mistral.ai/v1/chat/completions",
            api_key_env="OMNIA_DEFINITELY_UNSET_KEY_XYZ",
        ), allow=True)
        result = gw.complete(
            execution_id="gw-3", subject_id="agent-1", provider_id="mistral",
            prompt="hi",
        )
        self.assertEqual(result["status"], "EXECUTION_FAILED")
        self.assertIn("API_KEY_MISSING", result["error_note"])
        self.assertTrue(rt.audit()["chain_valid"])
        rt.close()

    def test_http_provider_without_key_env_config_rejected_locally(self):
        rt = _runtime()
        gw = GovernedModelGateway(runtime=rt)
        gw.register_provider(ProviderDescriptor(
            provider_id="bad", kind="HTTP_JSON", model="m",
            endpoint="https://api.mistral.ai/v1",
        ), allow=True)
        with self.assertRaises(ValueError) as ctx:
            gw.complete(
                execution_id="gw-4", subject_id="agent-1", provider_id="bad",
                prompt="hi",
            )
        self.assertIn("API_KEY_ENV_REQUIRED_FOR", str(ctx.exception))
        rt.close()


if __name__ == "__main__":
    unittest.main()
