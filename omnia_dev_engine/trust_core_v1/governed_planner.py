"""GovernedPlanner: bounded LLM plan proposals with deterministic validation.

The planner never executes anything. It asks a model (via an injected,
governed `ask` callable) for a JSON plan, parses it fail-closed, and accepts
it only when PlanValidator.report()["valid"] is True. Bounded retries carry
the validator's failure report back to the model as feedback.
"""
from __future__ import annotations

import json
from typing import Any, Callable

from omnia_dev_engine.trust_core_v1.plan_schema import (
    MAX_PLAN_STEPS,
    PlanProposal,
    PlanValidator,
)

AskFn = Callable[[str], str]

PROMPT_TEMPLATE = """You are the planner of OMNIA, a trust-governed system.
Produce a step-by-step plan for the goal below.

Respond with ONLY a JSON object (no prose, no markdown) of this exact shape:
{{"plan_id": "plan-...", "goal": "...", "created_at": "ISO-8601", "steps": [{{"step_id": "s1", "description": "...", "executor_kind": "SIMULATED", "depends_on": []}}]}}

Rules:
- step_id must be unique short ids (s1, s2, ...).
- executor_kind must be one of: {kinds}.
- depends_on lists earlier step_ids this step requires (empty list if none).
- Maximum {max_steps} steps.
- No destructive operations.

GOAL: {goal}
"""

CORRECTION_TEMPLATE = """
Your previous proposal was rejected by the deterministic validator:
{report}

Respond again with ONLY a corrected JSON object in the same shape.
"""


def _extract_json(text: str) -> dict[str, Any]:
    """Fail-closed JSON extraction: fenced block, then outermost braces."""
    if not isinstance(text, str):
        raise ValueError("MODEL_OUTPUT_NOT_TEXT")
    candidate = text.strip()
    if "```" in candidate:
        parts = candidate.split("```")
        for part in parts:
            trimmed = part.strip()
            if trimmed.startswith("json"):
                trimmed = trimmed[4:].strip()
            if trimmed.startswith("{"):
                candidate = trimmed
                break
    start = candidate.find("{")
    end = candidate.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("NO_JSON_OBJECT_FOUND")
    obj = json.loads(candidate[start:end + 1])
    if not isinstance(obj, dict):
        raise ValueError("JSON_NOT_OBJECT")
    return obj


class GovernedPlanner:
    """Bounded, validated, fail-closed plan proposal loop. No execution here."""

    def __init__(
        self,
        ask: AskFn,
        *,
        max_attempts: int = 3,
        max_steps: int = MAX_PLAN_STEPS,
    ) -> None:
        if not callable(ask):
            raise ValueError("ASK_MUST_BE_CALLABLE")
        if int(max_attempts) < 1:
            raise ValueError("MAX_ATTEMPTS_TOO_LOW")
        self._ask = ask
        self._max_attempts = int(max_attempts)
        self._max_steps = int(max_steps)

    def build_prompt(self, goal: str) -> str:
        return PROMPT_TEMPLATE.format(
            kinds=", ".join(PlanValidator(
                PlanProposal(plan_id="p", goal="g", steps=())
            )._kinds),
            max_steps=self._max_steps,
            goal=goal,
        )

    def propose(self, goal: str) -> dict[str, Any]:
        prompt = self.build_prompt(goal)
        feedback = ""
        attempts = 0
        last_report: dict[str, Any] | None = None
        last_error: str = ""
        while attempts < self._max_attempts:
            attempts += 1
            try:
                raw = self._ask(prompt + feedback)
            except Exception as exc:  # governed ask must not crash the loop
                last_error = f"ASK_FAILED:{type(exc).__name__}"
                break
            try:
                obj = _extract_json(raw)
                proposal = PlanProposal.from_payload(obj)
            except (ValueError, json.JSONDecodeError) as exc:
                last_error = f"PARSE_FAILED:{type(exc).__name__}"
                feedback = CORRECTION_TEMPLATE.format(
                    report=json.dumps({"error": str(exc)}, ensure_ascii=False))
                continue
            validator = PlanValidator(proposal, max_steps=self._max_steps)
            report = validator.report()
            last_report = report
            if report["valid"]:
                return {
                    "status": "PLAN_OK",
                    "plan": proposal,
                    "report": report,
                    "attempts": attempts,
                    "last_error": "",
                }
            feedback = CORRECTION_TEMPLATE.format(
                report=json.dumps(report, ensure_ascii=False))
        return {
            "status": "PLAN_INVALID",
            "plan": None,
            "report": last_report,
            "attempts": attempts,
            "last_error": last_error,
        }
