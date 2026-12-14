from __future__ import annotations

from typing import Any

from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.response_evaluator import EvaluationRecord
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime
from omnia_dev_engine.trust_core_v1.universal_data_model import canonical_digest


ACTION_TYPE = "EVALUATION:RECORD"
SCOPE = "evaluation:record"
EXECUTOR_KIND = "EVALUATION"

_REQUIRED_FIELDS = (
    "evaluation_id",
    "verdict",
    "agreement_ratio",
    "majority_providers",
    "evaluation_hash",
)


def evaluation_payload(evaluation: EvaluationRecord) -> dict[str, Any]:
    return {
        "evaluation_id": evaluation.evaluation_id,
        "verdict": evaluation.verdict,
        "agreement_ratio": round(evaluation.agreement_ratio, 4),
        "majority_providers": list(evaluation.majority_providers),
        "evaluation_hash": evaluation.evaluation_hash,
        "responses": [
            {"provider_id": r.provider_id, "output_digest": r.output_digest}
            for r in evaluation.responses
        ],
    }


class GovernedEvaluationLedger:
    """Persists EvaluationRecords as signed, replay-protected receipts in the governed ledger."""

    def __init__(self, runtime: GovernedRuntime) -> None:
        self._runtime = runtime
        runtime.register_executor(EXECUTOR_KIND, self._handle)

    def allow_recording(self) -> None:
        self._runtime.add_rule(PolicyRule(
            rule_id="ALLOW-EVALUATION-RECORD",
            action_type=ACTION_TYPE,
            risk_level="LOW",
            verdict="ALLOW",
            allowed_scopes=(),
            description="allow evaluation records into the signed ledger",
        ))

    def _handle(self, arguments: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(arguments, dict):
            raise ValueError("EVALUATION_PAYLOAD_MUST_BE_OBJECT")
        missing = [name for name in _REQUIRED_FIELDS if name not in arguments]
        if missing:
            raise ValueError(f"EVALUATION_PAYLOAD_INCOMPLETE:{','.join(missing)}")
        return dict(arguments)

    def record(
        self,
        *,
        execution_id: str,
        subject_id: str,
        evaluation: EvaluationRecord,
        risk_level: str = "LOW",
    ) -> dict[str, Any]:
        payload = evaluation_payload(evaluation)
        rec = self._runtime.execute(
            execution_id=execution_id,
            subject_id=subject_id,
            action_type=ACTION_TYPE,
            scope=SCOPE,
            risk_level=risk_level,
            executor_kind=EXECUTOR_KIND,
            arguments=payload,
        )
        return {
            "status": rec.status,
            "evaluation_id": evaluation.evaluation_id,
            "evaluation_hash": evaluation.evaluation_hash,
            "receipt_digest": rec.output_digest,
            "error_note": rec.error_note,
            "receipt": rec,
        }

    def verify_recorded(self, evaluation: EvaluationRecord, *, execution_id: str) -> bool:
        expected = canonical_digest(evaluation_payload(evaluation))
        for rec in self._runtime.receipts():
            if (
                rec.execution_id == execution_id
                and rec.executor_kind == EXECUTOR_KIND
                and rec.status == "EXECUTED"
                and rec.output_digest == expected
            ):
                return True
        return False
