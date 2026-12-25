"""OMNIA Phase 94A — governed cycle engine (L9 outer loop).

Wires the Phase 93 ProgressLedger, the Phase 92 ResearchDiscoveryStage
and ComputeDispatchPlanner into ONE governed cycle.  This is the
Magentic outer/inner loop made fail-closed:

- a cycle always begins with a frozen task_digest snapshot;
- the only model-facing act is discovery, and every idea it produces is
  born UNSUBSTANTIATED (the frontier ledger enforces this);
- the engine itself has NO power to promote, execute non-simulated
  steps, or close a cycle silently: promotion is a human ledger action,
  non-simulated kinds are policy-gated by the planner, and closing is
  an explicit governance call;
- re-planning inside a cycle shares the ledger's hard replan budget.

Stdlib-only.  Fail-closed everywhere.
"""

from __future__ import annotations

from typing import Any

from omnia_dev_engine.trust_core_v1.frontier_director import (
    ComputeDispatchPlanner,
    ResearchDiscoveryStage,
)
from omnia_dev_engine.trust_core_v1.progress_ledger import ProgressLedger

CYCLE_ENGINE_VERSION = "omnia-cycle-engine-v1"


class CycleEngineError(Exception):
    """Fail-closed violation of the cycle-engine contract."""


class GovernedCycleEngine:
    """One governed orchestration cycle: discover -> (human) -> dispatch."""

    def __init__(self, ledger: ProgressLedger,
                 discovery: ResearchDiscoveryStage,
                 planner: ComputeDispatchPlanner) -> None:
        if not isinstance(ledger, ProgressLedger):
            raise ValueError("LEDGER_MUST_BE_PROGRESS_LEDGER")
        if not isinstance(discovery, ResearchDiscoveryStage):
            raise ValueError("DISCOVERY_MUST_BE_RESEARCH_STAGE")
        if not isinstance(planner, ComputeDispatchPlanner):
            raise ValueError("PLANNER_MUST_BE_DISPATCH_PLANNER")
        self._ledger = ledger
        self._discovery = discovery
        self._planner = planner

    # ---- cycle lifecycle (governance actions) -----------------------------

    def run_cycle(self, cycle_id: str, task_digest: str,
                  objective: str, goal: str) -> dict[str, Any]:
        """Open a cycle and run governed discovery inside it.

        On discovery success the cycle stays OPEN with the recorded
        proposal ids in hand.  On discovery failure the cycle also stays
        OPEN (for human re-plan or closure) — never silently closed.
        """
        self._ledger.begin_cycle(cycle_id, task_digest, objective)
        result = self._discovery.discover(goal)
        if result["status"] == "RECORDED":
            n = len(result["recorded"])
            self._ledger.record_step(
                cycle_id, f"discovery recorded {n} proposals",
                receipt_ref=result.get("output_digest", ""))
            return {"status": "OPEN", "reason": "",
                    "recorded": result["recorded"],
                    "provider_id": result.get("provider_id", "")}
        self._ledger.record_step(
            cycle_id, f"discovery failed: {result.get('reason', '')}")
        return {"status": "STALLED",
                "reason": result.get("reason", "EXHAUSTED"),
                "recorded": [], "provider_id": ""}

    def replan(self, cycle_id: str, reason: str) -> dict[str, Any]:
        """Budgeted re-plan request.  The ProgressLedger owns the budget."""
        entry = self._ledger.request_replan(cycle_id, reason)
        return {"replan_index": entry.data["replan_index"],
                "max_replans": entry.data["max_replans"]}

    def attach_plan(self, cycle_id: str, proposal_id: str,
                    policy: Any = None) -> dict[str, Any]:
        """Attach a governed dispatch plan for a SUBSTANTIATED proposal.

        Refuses anything else: the planner raises NOT_SUBSTANTIATED for
        cold proposals and POLICY_GATE_REQUIRED for ungated kinds.  The
        engine never promotes; promotion happened (or did not) on the
        frontier ledger, by a human, with evidence receipts.
        """
        if self._ledger.cycle_state(cycle_id)["status"] != "OPEN":
            raise CycleEngineError("CYCLE_NOT_OPEN")
        plan = self._planner.plan_for(proposal_id, policy=policy)
        self._ledger.record_step(
            cycle_id,
            f"dispatch plan {plan['plan_id']} attached:"
            f" {len(plan['steps'])} steps",
            receipt_ref=plan["plan_id"])
        return plan

    def close(self, cycle_id: str, summary: str) -> dict[str, Any]:
        """Explicit governance closure.  Never called by the model."""
        entry = self._ledger.complete_cycle(cycle_id, summary)
        return {"entry_hash": entry.entry_hash,
                "summary": entry.data["summary"]}
