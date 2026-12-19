"""GovernedPipeline: the composed governed autonomy loop (Phase 77).

Composes the existing governed components into one pipeline, mapping the
OMNIA autonomy cycle onto signed receipts end-to-end:

    OBSERVE/PLAN  -> GovernedPlanner(ask)                     [L3]
    VALIDATE      -> PlanValidator (inside planner + engine)  [L4]
    EXECUTE       -> GovernedWorkflowEngine(run_step,         [L5]
                        rollback_step)  (safe halt + rollback)
    RE-PLAN       -> GovernedReplanner(ask) on failure        [L3]
    AUDIT         -> every attempt keeps its signed receipt   [L4]

The pipeline itself performs no I/O and makes no policy decisions: the model
channel (ask, typically already wrapped in GovernedProviderFallbackChain),
the forward step and the rollback are all injected governed callables, and
every plan is re-validated by PlanValidator with the pipeline's own
allowed_kinds before any step runs.

Repair discipline (fail-closed):
- At most max_repair_rounds re-plan rounds after the initial execution
  (total rounds <= 1 + max_repair_rounds); runaway repair loops are
  structurally impossible.
- A round is repaired only when the workflow outcome is PARTIAL or
  ROLLED_BACK.  PLAN_INVALID is NEVER repaired: it means the proposal
  violates standing policy (e.g. a disallowed executor kind), and no
  amount of re-asking may override policy.
- The pipeline never fabricates success: the final status is the last
  round's status, verbatim.
"""
from __future__ import annotations

from typing import Any, Callable

from omnia_dev_engine.trust_core_v1.governed_planner import GovernedPlanner
from omnia_dev_engine.trust_core_v1.plan_executor import DEFAULT_EXECUTOR_KINDS
from omnia_dev_engine.trust_core_v1.plan_schema import MAX_PLAN_STEPS, PlanProposal
from omnia_dev_engine.trust_core_v1.replanner import GovernedReplanner
from omnia_dev_engine.trust_core_v1.workflow_engine import GovernedWorkflowEngine

AskFn = Callable[[str], str]
RunStepFn = Callable[[Any], dict[str, Any]]

_REPAIRABLE = ("PARTIAL", "ROLLED_BACK")


class GovernedPipeline:
    def __init__(
        self,
        ask: AskFn,
        run_step: RunStepFn,
        rollback_step: RunStepFn,
        *,
        allowed_kinds: tuple[str, ...] = DEFAULT_EXECUTOR_KINDS,
        max_steps: int = MAX_PLAN_STEPS,
        reversible_steps: tuple[str, ...] = (),
        max_repair_rounds: int = 1,
        planner_attempts: int = 2,
        replan_attempts: int = 2,
    ) -> None:
        if not callable(ask):
            raise ValueError("ASK_MUST_BE_CALLABLE")
        if not callable(run_step):
            raise ValueError("RUN_STEP_MUST_BE_CALLABLE")
        if not callable(rollback_step):
            raise ValueError("ROLLBACK_STEP_MUST_BE_CALLABLE")
        if int(max_steps) < 1:
            raise ValueError("MAX_STEPS_TOO_LOW")
        if int(max_repair_rounds) < 0:
            raise ValueError("REPAIR_ROUNDS_NEGATIVE")
        self._allowed_kinds = tuple(allowed_kinds)
        self._max_steps = int(max_steps)
        self._reversible = tuple(reversible_steps)
        self._max_repair_rounds = int(max_repair_rounds)
        self._planner = GovernedPlanner(ask, max_attempts=int(planner_attempts),
                                        max_steps=self._max_steps)
        self._replanner = GovernedReplanner(ask, allowed_kinds=self._allowed_kinds,
                                            max_steps=self._max_steps,
                                            max_attempts=int(replan_attempts))
        self._run_step = run_step
        self._rollback_step = rollback_step

    def run(self, goal: str) -> dict[str, Any]:
        proposal = self._planner.propose(goal)
        if proposal["status"] != "PLAN_OK" or proposal["plan"] is None:
            return {
                "status": "PLAN_INVALID",
                "goal": goal,
                "plan_id": "",
                "rounds": [],
                "planner": proposal,
            }

        rounds: list[dict[str, Any]] = []
        current: PlanProposal = proposal["plan"]
        for round_no in range(1, self._max_repair_rounds + 2):
            # A fresh engine per round: a revised plan may legitimately drop
            # already-executed reversible steps, so the approved reversible
            # policy is intersected with THIS round's plan (fail-closed: only
            # explicitly-approved ids can ever be rolled back).
            plan_step_ids = {s.step_id for s in current.steps}
            reversible_here = tuple(
                sid for sid in self._reversible if sid in plan_step_ids
            )
            workflow = GovernedWorkflowEngine(
                self._run_step,
                self._rollback_step,
                allowed_kinds=self._allowed_kinds,
                max_steps=self._max_steps,
                reversible_steps=reversible_here,
            )
            res = workflow.execute(current)
            rounds.append({
                "round": round_no,
                "plan_id": res["plan_id"],
                "status": res["status"],
                "executed": list(res["executed"]),
                "failed_step": res["failed_step"],
                "skipped": list(res["skipped"]),
                "rolled_back": list(res["rolled_back"]),
                "rollback_failed": list(res["rollback_failed"]),
                "recovery_status": res["recovery_status"],
            })
            if res["status"] == "EXECUTED" or res["status"] == "PLAN_INVALID":
                return self._final(goal, rounds, res["status"])
            if round_no > self._max_repair_rounds:
                return self._final(goal, rounds, res["status"])

            repair = self._replanner.replan(
                current,
                executed=list(res["executed"]),
                failed_step=res["failed_step"],
                error_note=str(res["step_results"].get(res["failed_step"], {})
                               .get("error_note", "")),
                skipped=list(res["skipped"]),
            )
            if repair["status"] != "REPLAN_OK" or repair["plan"] is None:
                rounds.append({
                    "round": round_no,
                    "plan_id": "",
                    "status": "REPLAN_FAILED",
                    "executed": [],
                    "failed_step": "",
                    "skipped": [],
                    "rolled_back": [],
                    "rollback_failed": [],
                    "recovery_status": "NONE",
                    "last_error": repair["last_error"],
                })
                return self._final(goal, rounds, "REPLAN_FAILED")
            current = repair["plan"]

        return self._final(goal, rounds, rounds[-1]["status"])

    @staticmethod
    def _final(goal: str, rounds: list[dict[str, Any]], status: str) -> dict[str, Any]:
        return {
            "status": status,
            "goal": goal,
            "plan_id": rounds[-1].get("plan_id", "") if rounds else "",
            "rounds": rounds,
        }
