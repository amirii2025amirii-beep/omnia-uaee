"""GovernedReplanner: bounded, fail-closed re-planning after a step failure
(L3 of the OMNIA target architecture, Phase 76).

When a GovernedWorkflowEngine (or PlanExecutor) halts on a failed step, this
component asks the model for a REVISED plan.  It is the governed twin of the
initial planner, with repair-specific trust rules:

- Every ask is an injected governed callable, so each attempt keeps its own
  signed receipt on the model ledger (the engine itself performs no I/O).
- Total repair attempts are capped (max_attempts, default 2) — runaway
  re-planning loops are structurally impossible.
- Fail-closed acceptance: a revised plan is accepted only if (a) it parses,
  (b) PlanValidator accepts it under the same allowed_kinds/max_steps, and
  (c) it does NOT re-execute any step that already succeeded — completed
  work must never be re-run because a later step failed.  Re-attempting the
  FAILED step is allowed; that is the point of a repair.
- The repair prompt always carries the failure context (executed step ids,
  failed step id, error note, skipped step ids), so the model repairs from
  facts recorded in receipts, not from memory.
- The engine never fabricates success: REPLAN_OK only with a validated
  plan; otherwise REPLAN_FAILED with the last error note.
"""
from __future__ import annotations

import json
from typing import Any, Callable

from omnia_dev_engine.trust_core_v1.plan_executor import DEFAULT_EXECUTOR_KINDS
from omnia_dev_engine.trust_core_v1.plan_schema import MAX_PLAN_STEPS, PlanProposal, PlanValidator

AskFn = Callable[[str], str]


def _extract_json_payload(text: str) -> dict[str, Any]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("EMPTY_MODEL_TEXT")
    stripped = text.strip()
    try:
        obj = json.loads(stripped)
    except json.JSONDecodeError:
        start, end = stripped.find("{"), stripped.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("NO_JSON_OBJECT_IN_MODEL_TEXT")
        obj = json.loads(stripped[start:end + 1])
    if not isinstance(obj, dict):
        raise ValueError("PLAN_PAYLOAD_MUST_BE_OBJECT")
    return obj


class GovernedReplanner:
    def __init__(
        self,
        ask: AskFn,
        *,
        allowed_kinds: tuple[str, ...] = DEFAULT_EXECUTOR_KINDS,
        max_steps: int = MAX_PLAN_STEPS,
        max_attempts: int = 2,
    ) -> None:
        if not callable(ask):
            raise ValueError("ASK_MUST_BE_CALLABLE")
        if int(max_attempts) < 1:
            raise ValueError("MAX_ATTEMPTS_MUST_BE_POSITIVE")
        self._ask = ask
        self._allowed_kinds = tuple(allowed_kinds)
        self._max_steps = int(max_steps)
        self._max_attempts = int(max_attempts)

    def replan(
        self,
        original: PlanProposal,
        *,
        executed: list[str],
        failed_step: str,
        error_note: str = "",
        skipped: list[str] | None = None,
    ) -> dict[str, Any]:
        if not isinstance(original, PlanProposal):
            raise ValueError("ORIGINAL_MUST_BE_PLAN_PROPOSAL")
        executed = [str(s) for s in executed]
        skipped = [str(s) for s in (skipped or [])]
        prompt = self._build_prompt(original, executed, failed_step, error_note, skipped)

        attempts: list[dict[str, Any]] = []
        last_error = ""
        for n in range(1, self._max_attempts + 1):
            try:
                text = self._ask(prompt)
            except Exception as exc:
                last_error = "ASK_FAILED:" + type(exc).__name__
                attempts.append({"attempt": n, "status": "ASK_FAILED",
                                 "error_note": last_error})
                continue
            try:
                proposal = PlanProposal.from_payload(_extract_json_payload(text))
            except Exception as exc:
                last_error = "PARSE_FAILED:" + str(exc)
                attempts.append({"attempt": n, "status": "PARSE_FAILED",
                                 "error_note": last_error})
                continue
            report = PlanValidator(
                proposal,
                allowed_kinds=self._allowed_kinds,
                max_steps=self._max_steps,
            ).report()
            if not report["valid"]:
                last_error = "PLAN_INVALID"
                attempts.append({"attempt": n, "status": "PLAN_INVALID",
                                 "error_note": last_error})
                continue
            reused = sorted({s.step_id for s in proposal.steps
                             if s.step_id in set(executed)})
            if reused:
                last_error = "REUSED_EXECUTED_STEP:" + ",".join(reused)
                attempts.append({"attempt": n, "status": "REUSED_EXECUTED_STEP",
                                 "error_note": last_error})
                continue
            attempts.append({"attempt": n, "status": "REPLAN_OK", "error_note": ""})
            return {"status": "REPLAN_OK", "plan": proposal, "attempts": attempts,
                    "last_error": "", "report": report}
        return {"status": "REPLAN_FAILED", "plan": None, "attempts": attempts,
                "last_error": last_error, "report": {}}

    def _build_prompt(
        self,
        original: PlanProposal,
        executed: list[str],
        failed_step: str,
        error_note: str,
        skipped: list[str],
    ) -> str:
        original_steps = [
            {"step_id": s.step_id, "description": s.description,
             "executor_kind": s.executor_kind, "depends_on": list(s.depends_on)}
            for s in original.steps
        ]
        context = {
            "goal": original.goal,
            "original_plan_id": original.plan_id,
            "executed_steps": executed,
            "failed_step": failed_step,
            "failed_error_note": error_note,
            "skipped_steps": skipped,
            "original_steps": original_steps,
            "constraints": [
                "Return ONLY a JSON object with keys plan_id, goal, steps.",
                "Each step: step_id, description, executor_kind, depends_on.",
                f"executor_kind must be one of: {', '.join(self._allowed_kinds)}.",
                f"At most {self._max_steps} steps.",
                "Never repeat a step_id from executed_steps; completed work is done.",
                "You may re-attempt the failed step with a changed approach.",
            ],
        }
        return json.dumps({"task": "REPAIR_PLAN_AFTER_FAILURE", "context": context},
                          ensure_ascii=False)
