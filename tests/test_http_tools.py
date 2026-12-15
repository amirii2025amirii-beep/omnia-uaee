import unittest

from omnia_dev_engine.trust_core_v1.model_gateway import GovernedModelGateway
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY = b"http-tool-test-key-0000000000000000000"[:32]


class TestGovernedHttpTools(unittest.TestCase):
    def _gw(self) -> GovernedModelGateway:
        return GovernedModelGateway(runtime=GovernedRuntime(signing_key=KEY))

    def test_register_tool_rejects_non_https(self) -> None:
        gw = self._gw()
        with self.assertRaises(ValueError) as ctx:
            gw.register_tool(tool_id="ip", endpoint="http://api.example.com/v1", api_key_env="K")
        self.assertIn("HTTPS_REQUIRED", str(ctx.exception))
        gw.runtime.close()

    def test_register_tool_rejects_empty_ids(self) -> None:
        gw = self._gw()
        with self.assertRaises(ValueError):
            gw.register_tool(tool_id="  ", endpoint="https://api.example.com")
        with self.assertRaises(ValueError):
            gw.register_tool(tool_id="ip", endpoint="   ")
        gw.runtime.close()

    def test_tool_requires_api_key_env_config(self) -> None:
        gw = self._gw()
        gw.register_tool(tool_id="ip", endpoint="https://api.example.com/v1/ip", allow=True)
        with self.assertRaises(ValueError) as ctx:
            gw.call_tool(execution_id="t-1", subject_id="agent-1", tool_id="ip", payload={"q": 1})
        self.assertIn("API_KEY_ENV_REQUIRED_FOR", str(ctx.exception))
        gw.runtime.close()

    def test_unallowed_tool_blocked(self) -> None:
        gw = self._gw()
        gw.register_tool(tool_id="ip", endpoint="https://api.example.com/v1/ip",
                         api_key_env="OMNIA_UNSET_TOOL_KEY_XYZ", allow=False)
        result = gw.call_tool(execution_id="t-2", subject_id="agent-1", tool_id="ip", payload={"q": 1})
        self.assertEqual(result["status"], "BLOCKED_BY_GATE")
        self.assertTrue(gw.runtime.audit()["chain_valid"])
        gw.runtime.close()

    def test_missing_key_fails_closed(self) -> None:
        gw = self._gw()
        gw.register_tool(tool_id="ip", endpoint="https://api.example.com/v1/ip",
                         api_key_env="OMNIA_DEFINITELY_UNSET_TOOL_KEY_XYZ", allow=True)
        result = gw.call_tool(execution_id="t-3", subject_id="agent-1", tool_id="ip", payload={"q": 1})
        self.assertEqual(result["status"], "EXECUTION_FAILED")
        self.assertIn("API_KEY_MISSING", result["error_note"])
        self.assertTrue(gw.runtime.audit()["chain_valid"])
        gw.runtime.close()

    def test_payload_must_be_object(self) -> None:
        gw = self._gw()
        gw.register_tool(tool_id="ip", endpoint="https://api.example.com/v1/ip", api_key_env="K", allow=True)
        with self.assertRaises(ValueError) as ctx:
            gw.call_tool(execution_id="t-4", subject_id="agent-1", tool_id="ip", payload="nope")
        self.assertIn("TOOL_PAYLOAD_MUST_BE_OBJECT", str(ctx.exception))
        gw.runtime.close()

    def test_unknown_tool_rejected(self) -> None:
        gw = self._gw()
        with self.assertRaises(Exception):
            gw.call_tool(execution_id="t-5", subject_id="agent-1", tool_id="ghost", payload={})
        gw.runtime.close()


if __name__ == "__main__":
    unittest.main()
