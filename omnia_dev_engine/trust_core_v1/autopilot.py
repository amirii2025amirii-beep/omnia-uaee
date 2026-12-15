from __future__ import annotations

from dataclasses import dataclass

from omnia_dev_engine.trust_core_v1.evaluation_ledger import GovernedEvaluationLedger
from omnia_dev_engine.trust_core_v1.model_gateway import GovernedModelGateway
from omnia_dev_engine.trust_core_v1.response_evaluator import (
    ModelResponse,
    ResponseEvaluator,
)
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

ALLOWED_STEP_KINDS: tuple[str, ...] = ("MODEL_EVALUATION", "LOCAL_COMMAND")


@dataclass(frozen=True)
class MissionStep:
    step_id: str
    kind: str
    prompt: str = ""
    providers: tuple[str, ...] = ()
    argv: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.step_id.strip():
            raise ValueError("step_id required")
        if self.kind not in ALLOWED_STEP_KINDS:
            raise ValueError(f"Invalid step kind: {self.kind}")
        if self.kind == "MODEL_EVALUATION":
            if not self.prompt.strip():
                raise ValueError("MODEL_EVALUATION step requires prompt")
            if len(set(self.providers)) < 2:
                raise ValueError("MODEL_EVALUATION step requires at least two distinct providers")
        if self.kind == "LOCAL_COMMAND":
            if not self.argv or not all(a.strip() for a in self.argv):
                raise ValueError("LOCAL_COMMAND step requires non-empty argv")


@dataclass(frozen=True)
class MissionResult:
    mission_id: str
    steps_planned: int
    steps_executed: int
    stopped_reason: str
    step_statuses: tuple[str, ...]
    evaluations_recorded: int


class GovernedAutopilot:
    """Bounded autonomous loop: every step is a governed, signed, replay-protected execution."""

    def __init__(
        self,
        *,
        runtime: GovernedRuntime,
        gateway: GovernedModelGateway,
        evaluation_ledger: GovernedEvaluationLedger,
        subject_id: str = "autopilot",
        max_steps: int = 10,
    ) -> None:
        self._runtime = runtime
        self._gateway = gateway
        self._ledger = evaluation_ledger
        self._subject_id = subject_id.strip() or "autopilot"
        self._max_steps = max(1, int(max_steps))
        self._evaluator = ResponseEvaluator()

    def run_mission(
        self,
        *,
        mission_id: str,
        steps: tuple[MissionStep, ...] | list[MissionStep],
    ) -> MissionResult:
        if not mission_id.strip():
            raise ValueError("mission_id required")
        steps = tuple(steps)
        if not steps:
            raise ValueError("MISSION_REQUIRES_AT_LEAST_ONE_STEP")
        executed = 0
        statuses: list[str] = []
        evaluations = 0
        reason = "COMPLETED"
        for step in steps:
            if executed >= self._max_steps:
                reason = "STEP_BUDGET_REACHED"
                break
            status, recorded = self._run_step(mission_id=mission_id, step=step)
            statuses.append(status)
            executed += 1
            if recorded:
                evaluations += 1
            if status != "EXECUTED":
                reason = self._stop_reason_for(status)
                break
        return MissionResult(
            mission_id=mission_id.strip(),
            steps_planned=len(steps),
            steps_executed=executed,
            stopped_reason=reason,
            step_statuses=tuple(statuses),
            evaluations_recorded=evaluations,
        )

    def _stop_reason_for(self, status: str) -> str:
        if status == "BLOCKED_BY_GATE":
            return "STEP_BLOCKED_BY_GATE"
        if status == "EXECUTION_FAILED":
            return "STEP_EXECUTION_FAILED"
        return f"STEP_STATUS:{status}"

    def _run_step(self, *, mission_id: str, step: MissionStep) -> tuple[str, bool]:
        if step.kind == "MODEL_EVALUATION":
            return self._run_model_evaluation_step(mission_id=mission_id, step=step)
        return self._run_local_command_step(mission_id=mission_id, step=step)

    def _run_model_evaluation_step(self, *, mission_id: str, step: MissionStep) -> tuple[str, bool]:
        responses: list[ModelResponse] = []
        for provider_id in step.providers:
            result = self._gateway.complete(
                execution_id=f"{mission_id}:{step.step_id}:{provider_id}",
                subject_id=self._subject_id,
                provider_id=provider_id,
                prompt=step.prompt,
            )
            if result["status"] != "EXECUTED":
                return result["status"], False
            responses.append(ModelResponse.from_gateway_result(provider_id, result))
        record = self._evaluator.evaluate(
            evaluation_id=f"{mission_id}:{step.step_id}",
            responses=responses,
        )
        recorded = self._ledger.record(
            execution_id=f"eval:{mission_id}:{step.step_id}",
            subject_id=self._subject_id,
            evaluation=record,
        )
        return recorded["status"], recorded["status"] == "EXECUTED"

    def _run_local_command_step(self, *, mission_id: str, step: MissionStep) -> tuple[str, bool]:
        rec = self._runtime.execute(
            execution_id=f"{mission_id}:{step.step_id}",
            subject_id=self._subject_id,
            action_type="LOCAL_CMD",
            scope="local",
            risk_level="LOW",
            executor_kind="LOCAL_CMD",
            arguments={"argv": list(step.argv)},
        )
        return rec.status, False
