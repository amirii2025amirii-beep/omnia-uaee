"""GovernedWorkflowEngine: workflow execution with safe halt and bounded
rollback for explicitly-approved reversible steps (L5 of the OMNIA target
architecture, Phase 75).

Layering: this engine sits ON TOP of the existing governed plan machinery.
It reuses PlanValidator for dependency-ordered, fail-closed validation and
delegates every forward step and every rollback to injected governed
callables (typically thin wrappers over GovernedRuntime.execute), so each
action keeps its own signed receipt.  The engine itself performs no I/O,
holds no keys, and makes no policy decisions.

Trust properties:
- Nothing is reversible by default.  A step is rolled back only if its id
  appears in ``reversible_steps`` — an explicit, human-approved policy list
  passed at construction.  A reversible entry that is not part of the plan
  is rejected up front (fail-closed, no silent policy drift).
- Safe halt: on the first non-"EXECUTED" step result the engine stops
  forward execution immediately; later steps are never attempted and are
  reported as skipped.
- Bounded rollback: after a halt, executed reversible steps are rolled back
  in reverse execution order.  Rollback exceptions, non-dict results, and
  non-"EXECUTED" statuses are recorded, never propagated, and never abort
  the remaining rollbacks.
- The engine never fabricates success: "ROLLED_BACK" is reported only when
  every attempted rollback succeeded; otherwise "PARTIAL".
"""
from __future__ import annotations

from typing import Any, Callable

from omnia_dev_engine.trust_core_v1.plan_executor import DEFAULT_EXECUTOR_KINDS
from omnia_dev_engine.trust_core_v1.plan_schema import MAX_PLAN_STEPS, PlanProposal, PlanValidator

RunStepFn = Callable[[Any], dict[str, Any]]

SUCCESS_STATUS = "EXECUTED"


class GovernedWorkflowEngine:
    def __init__(
        self,
        run_step: RunStepFn,
        rollback_step: RunStepFn,
        *,
        allowed_kinds: tuple[str, ...] = DEFAULT_EXECUTOR_KINDS,
        max_steps: int = MAX_PLAN_STEPS,
        reversible_steps: tuple[str, ...] = (),
    ) -> None:
        if not callable(run_step):
            raise ValueError("RUN_STEP_MUST_BE_CALLABLE")
        if not callable(rollback_step):
            raise ValueError("ROLLBACK_STEP_MUST_BE_CALLABLE")
        if int(max_steps) < 1:
            raise ValueError("MAX_STEPS_TOO_LOW")
        self._run_step = run_step
        self._rollback_step = rollback_step
        self._allowed_kinds = tuple(allowed_kinds)
        self._max_steps = int(max_steps)
        self._reversible = tuple(dict.fromkeys(str(s) for s in reversible_steps))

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
            "rolled_back": [],
            "rollback_failed": [],
            "recovery_status": "NONE",
        }
        if not report["valid"]:
            return result

        steps = {s.step_id: s for s in proposal.steps}
        unknown = [s for s in self._reversible if s not in steps]
        if unknown:
            raise ValueError("REVERSIBLE_STEP_NOT_IN_PLAN:" + ",".join(sorted(unknown)))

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
                self._rollback(result, list(result["executed"]), steps)
                return result
            result["executed"].append(sid)

        result["status"] = "EXECUTED"
        return result

    def _rollback(
        self,
        result: dict[str, Any],
        executed: list[str],
        steps: dict[str, Any],
    ) -> None:
        targets = [sid for sid in executed if sid in self._reversible]
        for sid in reversed(targets):
            try:
                raw = self._rollback_step(steps[sid])
            except Exception as exc:  # fail-closed, never propagate
                raw = {"status": "ROLLBACK_ERROR:" + type(exc).__name__}
            if not isinstance(raw, dict):
                raw = {"status": "BAD_ROLLBACK_RESULT"}
            status = raw.get("status")
            note = str(raw.get("error_note") or "")
            if status == SUCCESS_STATUS:
                result["rolled_back"].append(sid)
            else:
                result["rollback_failed"].append({
                    "step_id": sid,
                    "error_note": note or str(status),
                })
        if not targets:
            result["recovery_status"] = "NONE"
        elif result["rollback_failed"]:
            result["recovery_status"] = "PARTIAL"
        else:
            result["recovery_status"] = "FULL"
        if result["recovery_status"] == "FULL":
            result["status"] = "ROLLED_BACK"
        else:
            result["status"] = "PARTIAL"
