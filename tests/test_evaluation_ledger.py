import hashlib
import unittest

from omnia_dev_engine.trust_core_v1.evaluation_ledger import GovernedEvaluationLedger
from omnia_dev_engine.trust_core_v1.response_evaluator import (
    EvaluationRecord,
    ModelResponse,
    ResponseEvaluator,
)
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY = b"evaluation-ledger-test-key-0000000000000"[:32]


def _resp(provider: str, text: str) -> ModelResponse:
    return ModelResponse(
        provider_id=provider,
        text=text,
        output_digest=hashlib.sha256(f"resp-{provider}-{text}".encode()).hexdigest(),
    )


def _record(evaluation_id: str) -> EvaluationRecord:
    return ResponseEvaluator().evaluate(
        evaluation_id=evaluation_id,
        responses=[_resp("a", "same"), _resp("b", "same")],
    )


def _record_disagreement(evaluation_id: str) -> EvaluationRecord:
    return ResponseEvaluator().evaluate(
        evaluation_id=evaluation_id,
        responses=[_resp("a", "one"), _resp("b", "two")],
    )


class TestGovernedEvaluationLedger(unittest.TestCase):
    def setUp(self) -> None:
        self.rt = GovernedRuntime(signing_key=KEY)
        self.ledger = GovernedEvaluationLedger(self.rt)
        self.ledger.allow_recording()

    def tearDown(self) -> None:
        self.rt.close()

    def test_records_evaluation_as_signed_receipt(self) -> None:
        rec = _record("eval-1")
        result = self.ledger.record(execution_id="eval-1", subject_id="agent-1", evaluation=rec)
        self.assertEqual(result["status"], "EXECUTED")
        audit = self.rt.audit()
        self.assertTrue(audit["chain_valid"])
        self.assertTrue(audit["signatures_valid"])
        self.assertTrue(self.ledger.verify_recorded(rec, execution_id="eval-1"))

    def test_blocked_without_policy(self) -> None:
        rt = GovernedRuntime(signing_key=KEY)
        ledger = GovernedEvaluationLedger(rt)
        rec = _record("eval-2")
        result = ledger.record(execution_id="eval-2", subject_id="agent-1", evaluation=rec)
        self.assertEqual(result["status"], "BLOCKED_BY_GATE")
        self.assertTrue(rt.audit()["chain_valid"])
        rt.close()

    def test_replay_blocked(self) -> None:
        rec = _record("eval-3")
        first = self.ledger.record(execution_id="eval-3", subject_id="agent-1", evaluation=rec)
        second = self.ledger.record(execution_id="eval-3", subject_id="agent-1", evaluation=rec)
        self.assertEqual(first["status"], "EXECUTED")
        self.assertEqual(second["status"], "BLOCKED_BY_GATE")
        self.assertIn("DUPLICATE_EXECUTION_ID", second["error_note"])

    def test_incomplete_payload_fails_closed(self) -> None:
        rec = self.rt.execute(
            execution_id="eval-4-bad",
            subject_id="agent-1",
            action_type="EVALUATION:RECORD",
            scope="evaluation:record",
            risk_level="LOW",
            executor_kind="EVALUATION",
            arguments={"verdict": "CONSENSUS"},
        )
        self.assertEqual(rec.status, "EXECUTION_FAILED")
        self.assertTrue(self.rt.audit()["chain_valid"])

    def test_verify_rejects_modified_record(self) -> None:
        rec = _record("eval-5")
        self.ledger.record(execution_id="eval-5", subject_id="agent-1", evaluation=rec)
        tampered = EvaluationRecord(
            evaluation_id=rec.evaluation_id,
            responses=rec.responses,
            verdict="DISAGREEMENT",
            agreement_ratio=rec.agreement_ratio,
            majority_providers=rec.majority_providers,
        )
        self.assertFalse(self.ledger.verify_recorded(tampered, execution_id="eval-5"))


if __name__ == "__main__":
    unittest.main()
