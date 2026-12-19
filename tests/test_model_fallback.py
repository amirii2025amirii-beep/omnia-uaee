import unittest

from omnia_dev_engine.trust_core_v1.model_fallback import (
    GovernedProviderFallbackChain,
    is_retryable,
)

OK_RESULT = {
    "status": "EXECUTED",
    "output": {"text": "hello"},
    "output_digest": "d",
    "error_note": "",
    "receipt": {"marker": "r"},
}

RATE_429 = {"status": "EXECUTION_FAILED", "output": None,
            "output_digest": "", "error_note": "EXECUTION_ERROR:HTTPNon2XX:429",
            "receipt": {"marker": "r"}}
KEY_MISSING = {"status": "EXECUTION_FAILED", "output": None,
               "output_digest": "", "error_note": "EXECUTION_ERROR:RuntimeError:API_KEY_MISSING:k",
               "receipt": {"marker": "r"}}
BLOCKED = {"status": "BLOCKED_BY_GATE", "output": None,
           "output_digest": "", "error_note": "BLOCKED_BY_GATE:DENIED",
           "receipt": {"marker": "r"}}


class FakeGateway:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def complete(self, *, execution_id, subject_id, provider_id, prompt, params=None):
        self.calls.append({
            "execution_id": execution_id,
            "provider_id": provider_id,
            "prompt": prompt,
            "subject_id": subject_id,
        })
        if self.script:
            return self.script.pop(0)
        return dict(OK_RESULT)


def _chain(gateway, providers, **kw):
    sleeps = []
    kw.setdefault("sleep_fn", sleeps.append)
    kw.setdefault("backoff_seconds", 1.0)
    chain = GovernedProviderFallbackChain(gateway, providers, **kw)
    return chain, sleeps


class TestRetryClassifier(unittest.TestCase):
    def test_retryable_only_for_transient_markers(self):
        self.assertTrue(is_retryable("EXECUTION_FAILED", "HTTP_NON_2XX:429"))
        self.assertTrue(is_retryable("EXECUTION_FAILED", "timeout while dialing"))
        self.assertFalse(is_retryable("EXECUTION_FAILED", "API_KEY_MISSING:k"))
        self.assertFalse(is_retryable("BLOCKED_BY_GATE", "429"))
        self.assertFalse(is_retryable("EXECUTED", ""))


class TestGovernedProviderFallbackChain(unittest.TestCase):
    def test_first_provider_success_no_retry(self):
        gw = FakeGateway([OK_RESULT])
        chain, sleeps = _chain(gw, ("a", "b"))
        res = chain.complete(subject_id="s", prompt="p")
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(res["provider_id"], "a")
        self.assertEqual(res["attempt"], 1)
        self.assertEqual(res["output"], {"text": "hello"})
        self.assertEqual(len(gw.calls), 1)
        self.assertEqual(sleeps, [])

    def test_429_then_second_provider_succeeds(self):
        gw = FakeGateway([RATE_429, OK_RESULT])
        chain, sleeps = _chain(gw, ("a", "b"), max_attempts_per_provider=1)
        res = chain.complete(subject_id="s", prompt="p")
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(res["provider_id"], "b")
        self.assertEqual([c["provider_id"] for c in gw.calls], ["a", "b"])
        self.assertEqual(len(res["attempts"]), 2)
        self.assertEqual(sleeps, [])

    def test_retry_with_backoff_then_success(self):
        gw = FakeGateway([RATE_429, OK_RESULT])
        chain, sleeps = _chain(gw, ("a",), max_attempts_per_provider=2)
        res = chain.complete(subject_id="s", prompt="p")
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(res["attempt"], 2)
        self.assertEqual(sleeps, [1.0])

    def test_all_providers_exhausted_fails_closed(self):
        gw = FakeGateway([RATE_429] * 6)
        chain, sleeps = _chain(gw, ("a", "b", "c"), max_attempts_per_provider=2)
        res = chain.complete(subject_id="s", prompt="p")
        self.assertEqual(res["status"], "ALL_PROVIDERS_FAILED")
        self.assertEqual(len(res["attempts"]), 6)
        self.assertEqual(len(gw.calls), 6)
        self.assertEqual(sleeps, [1.0, 1.0, 1.0])

    def test_non_retryable_fails_fast_to_next_provider(self):
        gw = FakeGateway([KEY_MISSING, OK_RESULT])
        chain, sleeps = _chain(gw, ("a", "b"), max_attempts_per_provider=3)
        res = chain.complete(subject_id="s", prompt="p")
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(len(gw.calls), 2)
        self.assertEqual(sleeps, [])

    def test_blocked_by_gate_not_retried(self):
        gw = FakeGateway([BLOCKED, OK_RESULT])
        chain, _ = _chain(gw, ("a", "b"))
        res = chain.complete(subject_id="s", prompt="p")
        self.assertEqual(res["status"], "EXECUTED")
        self.assertEqual(len(gw.calls), 2)

    def test_execution_ids_unique_and_prefixed(self):
        gw = FakeGateway([RATE_429, RATE_429, OK_RESULT])
        chain, _ = _chain(gw, ("a", "b"), max_attempts_per_provider=2,
                          execution_id_prefix="demo")
        chain.complete(subject_id="s", prompt="p")
        ids = [c["execution_id"] for c in gw.calls]
        self.assertEqual(len(set(ids)), len(ids))
        self.assertTrue(all(i.startswith("demo-") for i in ids))

    def test_invalid_constructor(self):
        with self.assertRaises(ValueError):
            GovernedProviderFallbackChain(object(), ("a",))
        with self.assertRaises(ValueError):
            GovernedProviderFallbackChain("nope", ("a",))
        with self.assertRaises(ValueError):
            GovernedProviderFallbackChain(lambda **k: OK_RESULT, ())
        with self.assertRaises(ValueError):
            GovernedProviderFallbackChain(lambda **k: OK_RESULT, ("a",),
                                          max_attempts_per_provider=0)
        with self.assertRaises(ValueError):
            GovernedProviderFallbackChain(lambda **k: OK_RESULT, ("a",),
                                          backoff_seconds=-1)

    def test_non_dict_gateway_result_fails_closed(self):
        gw = FakeGateway([])
        gw.complete = lambda **k: "not-a-dict"
        chain, _ = _chain(gw, ("a",))
        with self.assertRaises(ValueError):
            chain.complete(subject_id="s", prompt="p")


if __name__ == "__main__":
    unittest.main()
