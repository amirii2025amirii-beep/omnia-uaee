import hashlib
import unittest

from omnia_dev_engine.trust_core_v1.response_evaluator import (
    EvaluationRecord,
    ModelResponse,
    ResponseEvaluator,
)


def _digest(text: str) -> str:
    return hashlib.sha256(json_payload(text)).hexdigest()


def json_payload(text: str) -> bytes:
    import json
    return json.dumps({"ok": True, "text": text}, sort_keys=True, separators=(",", ":")).encode()


def _resp(provider: str, text: str) -> ModelResponse:
    return ModelResponse(provider_id=provider, text=text, output_digest=hashlib.sha256(f"resp-{provider}-{text}".encode()).hexdigest())


class TestModelResponse(unittest.TestCase):
    def test_rejects_bad_digest(self):
        with self.assertRaises(ValueError):
            ModelResponse(provider_id="a", text="t", output_digest="nothex")

    def test_from_gateway_result_refuses_ungoverned(self):
        with self.assertRaises(ValueError) as ctx:
            ModelResponse.from_gateway_result("a", {"status": "BLOCKED_BY_GATE"})
        self.assertIn("REFUSING_UNGOVERNED_RESPONSE", str(ctx.exception))

    def test_from_gateway_result_accepts_executed(self):
        resp = ModelResponse.from_gateway_result("a", {
            "status": "EXECUTED",
            "output": {"text": "answer"},
            "output_digest": hashlib.sha256(b"x").hexdigest(),
        })
        self.assertEqual(resp.text, "answer")


class TestResponseEvaluator(unittest.TestCase):
    def test_consensus(self):
        evaluator = ResponseEvaluator()
        record = evaluator.evaluate(evaluation_id="e1", responses=[
            _resp("a", "The answer is 42"),
            _resp("b", "  the   answer  is  42 "),
        ])
        self.assertEqual(record.verdict, "CONSENSUS")
        self.assertEqual(record.agreement_ratio, 1.0)
        self.assertEqual(record.majority_providers, ("a", "b"))

    def test_full_disagreement(self):
        evaluator = ResponseEvaluator()
        record = evaluator.evaluate(evaluation_id="e2", responses=[
            _resp("a", "one"), _resp("b", "two"), _resp("c", "three"),
        ])
        self.assertEqual(record.verdict, "DISAGREEMENT")
        self.assertEqual(record.agreement_ratio, 1 / 3)

    def test_partial_agreement_with_majority(self):
        evaluator = ResponseEvaluator()
        record = evaluator.evaluate(evaluation_id="e3", responses=[
            _resp("a", "same"), _resp("b", "same"), _resp("c", "different"),
        ])
        self.assertEqual(record.verdict, "PARTIAL_AGREEMENT")
        self.assertEqual(record.agreement_ratio, 2 / 3)
        self.assertEqual(record.majority_providers, ("a", "b"))

    def test_needs_two_responses(self):
        evaluator = ResponseEvaluator()
        with self.assertRaises(ValueError):
            evaluator.evaluate(evaluation_id="e4", responses=[_resp("a", "x")])

    def test_duplicate_provider_rejected(self):
        evaluator = ResponseEvaluator()
        with self.assertRaises(ValueError):
            evaluator.evaluate(evaluation_id="e5", responses=[
                _resp("a", "x"), _resp("a", "y"),
            ])

    def test_evaluation_record_is_hashed_and_frozen(self):
        evaluator = ResponseEvaluator()
        rec = evaluator.evaluate(evaluation_id="e6", responses=[
            _resp("a", "same"), _resp("b", "same"),
        ])
        self.assertIsInstance(rec, EvaluationRecord)
        self.assertTrue(rec.evaluation_hash)
        with self.assertRaises(Exception):
            rec.verdict = "CONSENSUS"


if __name__ == "__main__":
    unittest.main()
