"""GovernedParallelExecutor: parallel execution of independent plan steps
over the dependency graph (L5 remainder, Phase 78).

The sequential PlanExecutor runs the validator's dependency order one step
at a time.  This executor exploits the SAME validated graph: steps whose
dependencies are all satisfied form a "wave" and run CONCURRENTLY on a
bounded worker pool, while waves themselves remain strictly ordered — a
step never starts before every step it depends on has finished.

Trust properties:
- Every step still goes through the single injected governed run_step, so
  each execution keeps its own signed receipt exactly as before.  Parallel
  speed-up never bypasses governance; it only packs governed calls.
- Bounded concurrency: at most max_workers steps run at once
  (MAX_WORKERS_TOO_LOW guards the bound).  max_workers=1 degenerates to
  the sequential behaviour.
- Deterministic recording: results are keyed by step_id, executed is
  ordered by (wave, step_id) and each wave is sorted, so two runs of the
  same plan against the same world produce byte-identical reports.
- Fail-closed: the first non-"EXECUTED" result in a wave halts the plan —
  later waves are never started and their steps are reported as skipped.
  The failed step is the sorted-first failing step of its wave, and
  run_step exceptions / non-dict results are converted to failure notes,
  never propagated.
- The executor performs no I/O, holds no keys, and makes no policy
  decisions; PlanValidator (same allowed_kinds/max_steps) re-validates the
  plan before anything runs.
- NOTE for integrators: run_step must be thread-safe.  The governance
  core's SQLite ledger requires external serialization if a single
  connection is shared; pass max_workers=1 unless the callable is safe.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

from omnia_dev_engine.trust_core_v1.plan_executor import DEFAULT_EXECUTOR_KINDS
from omnia_dev_engine.trust_core_v1.plan_schema import MAX_PLAN_STEPS, PlanProposal, PlanValidator

RunStepFn = Callable[[Any], dict[str, Any]]

SUCCESS_STATUS = "EXECUTED"
DEFAULT_MAX_WORKERS = 4


class GovernedParallelExecutor:
    def __init__(
        self,
        run_step: RunStepFn,
        *,
        allowed_kinds: tuple[str, ...] = DEFAULT_EXECUTOR_KINDS,
        max_steps: int = MAX_PLAN_STEPS,
        max_workers: int = DEFAULT_MAX_WORKERS,
    ) -> None:
        if not callable(run_step):
            raise ValueError("RUN_STEP_MUST_BE_CALLABLE")
        if int(max_steps) < 1:
            raise ValueError("MAX_STEPS_TOO_LOW")
        if int(max_workers) < 1:
            raise ValueError("MAX_WORKERS_TOO_LOW")
        self._run_step = run_step
        self._allowed_kinds = tuple(allowed_kinds)
        self._max_steps = int(max_steps)
        self._max_workers = int(max_workers)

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
            "waves": [],
        }
        if not report["valid"]:
            return result

        steps = {s.step_id: s for s in proposal.steps}
        deps = {sid: [d for d in steps[sid].depends_on if d in steps]
                for sid in steps}

        executed: list[str] = []
        done: set[str] = set()
        remaining = set(steps)
        waves: list[list[str]] = []

        while remaining:
            wave = sorted(
                sid for sid in remaining
                if all(d in done for d in deps[sid])
            )
            if not wave:  # defensive: validator already rejects cycles
                break
            waves.append(wave)
            failed = self._run_wave(wave, steps, result)
            for sid in wave:
                if result["step_results"][sid]["status"] == SUCCESS_STATUS:
                    done.add(sid)
                    executed.append(sid)
            if failed:
                result["status"] = "PARTIAL"
                result["failed_step"] = failed
                result["executed"] = executed
                result["skipped"] = sorted(remaining - done - {failed})
                result["waves"] = waves
                return result
            remaining -= done

        result["status"] = "EXECUTED"
        result["executed"] = executed
        result["waves"] = waves
        return result

    def _run_wave(
        self,
        wave: list[str],
        steps: dict[str, Any],
        result: dict[str, Any],
    ) -> str:
        """Run one wave concurrently; return the sorted-first failed id."""
        with ThreadPoolExecutor(max_workers=min(self._max_workers, len(wave))) as pool:
            futures = {pool.submit(self._safe_run, steps[sid]): sid
                       for sid in wave}
            for fut, sid in futures.items():
                entry = fut.result()
                entry["step_id"] = sid
                entry["executor_kind"] = steps[sid].executor_kind
                result["step_results"][sid] = entry
        for sid in wave:
            if result["step_results"][sid]["status"] != SUCCESS_STATUS:
                return sid
        return ""

    def _safe_run(self, step: Any) -> dict[str, Any]:
        try:
            raw = self._run_step(step)
        except Exception as exc:  # fail-closed, never propagate
            raw = {"status": "RUN_STEP_ERROR:" + type(exc).__name__}
        if not isinstance(raw, dict):
            raw = {"status": "BAD_RESULT_TYPE"}
        status = raw.get("status")
        if not isinstance(status, str) or not status:
            status = "NO_STATUS"
        entry = dict(raw)
        entry["status"] = status
        return entry
