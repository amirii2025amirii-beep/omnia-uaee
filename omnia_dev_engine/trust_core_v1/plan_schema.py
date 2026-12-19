"""Deterministic plan schema and validator for governed planning (P4).

PlanProposal is a typed envelope around LLM-produced plans.
PlanValidator is read-only and fail-closed: malformed plans produce a
report, never an execution. No receipts are produced here.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Any

from omnia_dev_engine.trust_core_v1.execution_broker import ALLOWED_EXECUTOR_KINDS

MAX_PLAN_STEPS = 64


@dataclass(frozen=True)
class PlanStep:
    step_id: str
    description: str
    executor_kind: str
    depends_on: tuple[str, ...] = ()

    def payload(self) -> dict[str, Any]:
        return {
            "step_id": self.step_id,
            "description": self.description,
            "executor_kind": self.executor_kind,
            "depends_on": list(self.depends_on),
        }

    @staticmethod
    def from_payload(obj: Any) -> "PlanStep":
        if not isinstance(obj, dict):
            raise ValueError("STEP_PAYLOAD_MUST_BE_OBJECT")
        deps = obj.get("depends_on") or ()
        return PlanStep(
            step_id=str(obj.get("step_id") or ""),
            description=str(obj.get("description") or ""),
            executor_kind=str(obj.get("executor_kind") or ""),
            depends_on=tuple(str(d) for d in deps),
        )


@dataclass(frozen=True)
class PlanProposal:
    plan_id: str
    goal: str
    steps: tuple[PlanStep, ...]
    created_at: str = ""

    def payload(self) -> dict[str, Any]:
        return {
            "plan_id": self.plan_id,
            "goal": self.goal,
            "created_at": self.created_at,
            "steps": [s.payload() for s in self.steps],
        }

    @staticmethod
    def from_payload(obj: Any) -> "PlanProposal":
        if not isinstance(obj, dict):
            raise ValueError("PLAN_PAYLOAD_MUST_BE_OBJECT")
        raw_steps = obj.get("steps") or []
        return PlanProposal(
            plan_id=str(obj.get("plan_id") or ""),
            goal=str(obj.get("goal") or ""),
            created_at=str(obj.get("created_at") or ""),
            steps=tuple(PlanStep.from_payload(s) for s in raw_steps),
        )


class PlanValidator:
    """Read-only plan validator: cycles (3-color DFS), dangling step refs,
    executor-kind policy, duplicate ids, empty fields, step budget.
    execution_order() returns a Kahn topological order ([] when cyclic)."""

    def __init__(
        self,
        proposal: PlanProposal,
        allowed_kinds: tuple[str, ...] = ALLOWED_EXECUTOR_KINDS,
        max_steps: int = MAX_PLAN_STEPS,
    ) -> None:
        self._plan = proposal
        self._kinds = tuple(allowed_kinds)
        self._max_steps = int(max_steps)

    def _index(self) -> dict[str, tuple[str, tuple[str, ...]]]:
        idx: dict[str, tuple[str, tuple[str, ...]]] = {}
        for s in self._plan.steps:
            if not s.step_id.strip():
                continue
            idx[s.step_id] = (s.executor_kind, tuple(s.depends_on))
        return idx

    def _cycles(self, idx: dict[str, tuple[str, tuple[str, ...]]]) -> list[list[str]]:
        color: dict[str, int] = {}
        cycles: list[list[str]] = []
        path: list[str] = []

        def dfs(nid: str) -> None:
            color[nid] = 1
            path.append(nid)
            for r in idx[nid][1]:
                if r not in idx:
                    continue
                c = color.get(r, 0)
                if c == 0:
                    dfs(r)
                elif c == 1:
                    cyc = sorted(path[path.index(r):])
                    if cyc not in cycles:
                        cycles.append(cyc)
            path.pop()
            color[nid] = 2

        for nid in sorted(idx):
            if color.get(nid, 0) == 0:
                dfs(nid)
        return cycles

    def execution_order(self) -> list[str]:
        idx = self._index()
        indeg = {nid: 0 for nid in idx}
        dependents: dict[str, list[str]] = {nid: [] for nid in idx}
        for nid in idx:
            for r in idx[nid][1]:
                if r in idx:
                    indeg[nid] += 1
                    dependents[r].append(nid)
        ready = deque(sorted(n for n, d in indeg.items() if d == 0))
        order: list[str] = []
        while ready:
            nid = ready.popleft()
            order.append(nid)
            for m in dependents[nid]:
                indeg[m] -= 1
                if indeg[m] == 0:
                    ready.append(m)
        return order if len(order) == len(idx) else []

    def report(self) -> dict[str, Any]:
        idx = self._index()
        ids = [s.step_id for s in self._plan.steps]
        duplicates = sorted({i for i in ids if ids.count(i) > 1})
        dangling = [
            {"step_id": nid, "missing": sorted({r for r in idx[nid][1] if r not in idx})}
            for nid in sorted(idx)
            if any(r not in idx for r in idx[nid][1])
        ]
        bad_kinds = [
            {"step_id": nid, "kind": idx[nid][0]}
            for nid in sorted(idx)
            if idx[nid][0] not in self._kinds
        ]
        empty_fields = sorted({
            s.step_id.strip() or "<unnamed>"
            for s in self._plan.steps
            if not s.step_id.strip() or not s.description.strip()
        })
        cycles = self._cycles(idx)
        over_limit = len(self._plan.steps) > self._max_steps
        roots = [nid for nid in sorted(idx) if not idx[nid][1]]
        valid = bool(self._plan.steps) and not (
            cycles or dangling or bad_kinds or duplicates
            or empty_fields or over_limit
        )
        return {
            "plan_id": self._plan.plan_id,
            "goal": self._plan.goal,
            "steps": len(self._plan.steps),
            "step_ids": sorted(idx),
            "roots": roots,
            "cycles": cycles,
            "dangling": dangling,
            "bad_kinds": bad_kinds,
            "duplicates": duplicates,
            "empty_fields": empty_fields,
            "over_limit": over_limit,
            "max_steps": self._max_steps,
            "acyclic": not cycles,
            "order": self.execution_order(),
            "valid": valid,
        }
