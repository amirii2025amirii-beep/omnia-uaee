"""GovernedPlanExecutor: deterministic, fail-closed plan execution (P4).

Executes a validated PlanProposal step by step, in the Kahn order produced by
PlanValidator.execution_order().  Every step is dispatched through an injected
governed ``run_step`` callable (typically a thin wrapper over
GovernedRuntime.execute), so this module itself performs no I/O, holds no
keys, and makes no policy decisions.  On the first step whose result does not
report status "EXECUTED" the executor stops immediately: no later step is
ever attempted, so no step can run before its dependencies succeeded.
"""
from __future__ import annotations

from typing import Any, Callable

from omnia_dev_engine.trust_core_v1.plan_schema import (
    MAX_PLAN_STEPS,
    PlanProposal,
    PlanValidator,
)

# Standing policy: only these kinds are executable by default. LOCAL_CMD and
# everything else require an explicit, human-approved override at construction.
DEFAULT_EXECUTOR_KINDS = ("SIMULATED", "HTTP")

RunStepFn = Callable[[Any], dict[str, Any]]

SUCCESS_STATUS = "EXECUTED"


class PlanExecutor:
    """Bounded, dependency-ordered, fail-closed plan execution.

    The executor never trusts its input: it re-validates the proposal with
    PlanValidator before touching run_step, and treats every non-"EXECUTED"
    step result (including exceptions, non-dict results, and missing status)
    as a hard stop.
    """

    def __init__(
        self,
        run_step: RunStepFn,
        *,
        allowed_kinds: tuple[str, ...] = DEFAULT_EXECUTOR_KINDS,
        max_steps: int = MAX_PLAN_STEPS,
    ) -> None:
        if not callable(run_step):
            raise ValueError("RUN_STEP_MUST_BE_CALLABLE")
        if int(max_steps) < 1:
            raise ValueError("MAX_STEPS_TOO_LOW")
        self._run_step = run_step
        self._allowed_kinds = tuple(allowed_kinds)
        self._max_steps = int(max_steps)

    def execute(self, proposal: PlanProposal) -> dict[str, Any]:
        validator = PlanValidator(
            proposal,
            allowed_kinds=self._allowed_kinds,
            max_steps=self._max_steps,
        )
        report = validator.report()
        result: dict[str, Any] = {
            "plan_id": getattr(proposal, "plan_id", ""),
            "goal": getattr(proposal, "goal", ""),
            "status": "PLAN_INVALID",
            "report": report,
            "executed": [],
            "failed_step": "",
            "skipped": [],
            "step_results": {},
        }
        if not report["valid"]:
            return result

        steps = {s.step_id: s for s in proposal.steps}
        order: list[str] = list(report["order"])

        for sid in order:
            try:
                raw = self._run_step(steps[sid])
            except Exception as exc:  # fail-closed, never propagate
                raw = {"status": "RUN_STEP_ERROR:" + type(exc).__name__}
            if not isinstance(raw, dict):
                raw = {"status": "BAD_RESULT_TYPE"}
            status = raw.get("status")
            if not isinstance(status, str) or not status:
                status = "NO_STATUS"
            entry = dict(raw)
            entry["status"] = status
            entry["step_id"] = sid
            entry["executor_kind"] = steps[sid].executor_kind
            result["step_results"][sid] = entry
            if status != SUCCESS_STATUS:
                result["failed_step"] = sid
                result["skipped"] = list(order[order.index(sid) + 1:])
                result["status"] = "PARTIAL"
                return result
            result["executed"].append(sid)

        result["status"] = "EXECUTED"
        return result
