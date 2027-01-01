"""Cognitive autoloop v1 — the fully self-designing loop (queue step 069).

Step 067 made the loop EXECUTABLE (CognitiveSelfLoopV1); step 068 made the
loop SELF-DESIGNING when driven from outside (CognitiveLoopDesignerV1);
this step removes the last manual input: the BINDINGS themselves.

    CognitiveAutoLoopV1(repo_root).run(...)

    for cycle in 1..N:
        design  = designer.design(genesis_ledger, registry, ...)   # 068
        report  = selfloop.run(bindings=design.to_bindings(), ...)  # 067
        design_ledger.set_outcome(design, OK / FAILED)             # audit
        # the recorded outcomes change the ledger, so the NEXT design
        # is automatically different — no human ever names a capability

Everything downstream is the REAL stack: discover (5) -> plan -> generate
-> verify -> execute (7) -> synthesize (6/v3_4) -> rediscover (5) ->
evaluate -> record -> revise -> design(next). Failures are DATA at both
levels: a failed cycle becomes DESIGN_APPLIED_FAILED in the design
ledger AND excludes the failed capabilities from future designs through
the designer's ledger analysis.

- Zero manual bindings: run() takes NO bindings parameter at all.
- Deterministic: same ledgers + registry -> same designs, same sha
  chain, same outcomes.
- Fail-closed: geometry (workspace outside allowed_root) is a hard
  error; NO_VIABLE_CANDIDATES surfaces as a wrapped design error; every
  design decision is recorded before the next cycle reads it.
- Zero runtime coupling (jarvis untouched); own modules only.
"""


from __future__ import annotations

from pathlib import Path
from typing import Any

from omnia_dev_engine.cognitive.capability_discovery_v1 import (
    CapabilityDiscoveryV1,
)
from omnia_dev_engine.cognitive.cognitive_genesis_v1 import (
    OUTCOME_VERIFIED_EXECUTED_OK,
    PersistentGenesisLedger,
)
from omnia_dev_engine.cognitive.cognitive_loop_designer_v1 import (
    DESIGN_OUTCOME_APPLIED_FAILED,
    DESIGN_OUTCOME_APPLIED_OK,
    CognitiveLoopDesignerV1,
    DesignerError,
    PersistentDesignLedger,
)
from omnia_dev_engine.cognitive.cognitive_selfloop_v1 import (
    CognitiveSelfLoopV1,
)

AUTOLOOP_VERSION = "cognitive_autoloop_v1"


class AutoLoopError(Exception):
    pass


class CognitiveAutoLoopV1:
    """N fully self-designed cycles: design -> run -> audit -> repeat."""

    def __init__(self, repo_root: str | Path) -> None:
        root = Path(repo_root)
        if not root.is_dir():
            raise AutoLoopError("REPO_ROOT_MISSING")
        self._repo_root = root
        self._loop = CognitiveSelfLoopV1(repo_root)
        self._designer = CognitiveLoopDesignerV1(repo_root)

    # -- helpers ------------------------------------------------------

    @staticmethod
    def _workspace(
        workspace_root: str | Path, allowed_root: str | Path
    ) -> None:
        ws = Path(workspace_root)
        root = Path(allowed_root)
        if not root.is_dir():
            raise AutoLoopError("ALLOWED_ROOT_MISSING")
        resolved_root = root.resolve()
        try:
            resolved_ws = ws.resolve()
            resolved_ws.relative_to(resolved_root)
        except ValueError as exc:
            raise AutoLoopError(
                "WORKSPACE_OUTSIDE_ALLOWED_ROOT:" + str(ws)
            ) from exc

    def _registry(
        self, registry: dict[str, Any] | None,
        packages: tuple[str, ...] | None,
    ) -> dict[str, Any]:
        if registry is not None:
            return registry
        if packages is None:
            return CapabilityDiscoveryV1(self._repo_root).discover()
        return CapabilityDiscoveryV1(
            self._repo_root, packages=packages
        ).discover()

    # -- the autonomous loop -------------------------------------------

    def run(
        self,
        *,
        genesis_id: str,
        genesis_ledger: PersistentGenesisLedger,
        design_ledger: PersistentDesignLedger,
        workspace_root: str | Path,
        allowed_root: str | Path,
        cycles: int = 1,
        registry: dict[str, Any] | None = None,
        packages: tuple[str, ...] | None = None,
        candidate_pool: list[str] | tuple[str, ...] | None = None,
        max_stages: int = 2,
        objective_prefix: str = "autonomous",
    ) -> dict[str, Any]:
        if not isinstance(cycles, int) or isinstance(cycles, bool) or cycles < 1:
            raise AutoLoopError("INVALID_CYCLES")
        if not isinstance(genesis_ledger, PersistentGenesisLedger):
            raise AutoLoopError("INVALID_GENESIS_LEDGER")
        if not isinstance(design_ledger, PersistentDesignLedger):
            raise AutoLoopError("INVALID_DESIGN_LEDGER")
        # Geometry first (hard error), then knowledge.
        self._workspace(workspace_root, allowed_root)
        registry = self._registry(registry, packages)

        cycle_reports: list[dict[str, Any]] = []
        design_shas: list[str] = []
        design_outcomes: list[str] = []
        lessons: list[str] = []

        for cycle in range(1, cycles + 1):
            # 1. The loop designs its own cycle from the real ledger.
            try:
                design = self._designer.design(
                    genesis_id=genesis_id,
                    ledger=genesis_ledger,
                    registry=registry,
                    candidate_pool=candidate_pool,
                    max_stages=max_stages,
                    objective_prefix=objective_prefix,
                )
            except DesignerError as exc:
                raise AutoLoopError(
                    "DESIGN_FAILED:" + str(exc)
                ) from exc

            # 2. Run ONE real selfloop cycle with the designed bindings.
            report = self._loop.run(
                genesis_id=genesis_id,
                objective=design.objective,
                bindings=design.to_bindings(),
                ledger=genesis_ledger,
                workspace_root=workspace_root,
                allowed_root=allowed_root,
                cycles=1,
                registry=registry,
            )
            for lesson in report["final_lessons"]:
                if lesson not in lessons:
                    lessons.append(lesson)

            # 3. Audit the design decision (outcome of what it produced).
            outcome = report["outcomes"][0]
            design_outcome = (
                DESIGN_OUTCOME_APPLIED_OK
                if outcome == OUTCOME_VERIFIED_EXECUTED_OK
                else DESIGN_OUTCOME_APPLIED_FAILED
            )
            design_ledger.record(design, outcome=design_outcome)

            design_shas.append(design.design_sha256)
            design_outcomes.append(design_outcome)
            syn = report["cycle_reports"][0].get("synthesis")
            cycle_reports.append({
                "autoloop_version": AUTOLOOP_VERSION,
                "cycle": cycle,
                "design_sha256": design.design_sha256,
                "designed_bindings": [
                    b["capability_id"] for b in design.bindings
                ],
                "objective": design.objective,
                "design_outcome": design_outcome,
                "outcome": outcome,
                "error": report["cycle_reports"][0].get("error", ""),
                "self_extension_verified":
                    report["self_extension_verified"],
                "new_capability_id": (
                    syn["new_capability_id"] if syn else None
                ),
                "lessons_for_next": report["final_lessons"],
            })

        ok = OUTCOME_VERIFIED_EXECUTED_OK
        return {
            "autoloop_version": AUTOLOOP_VERSION,
            "genesis_id": genesis_id,
            "cycles_requested": cycles,
            "cycles_run": len(cycle_reports),
            "design_sha256s": design_shas,
            "designs_all_distinct": (
                len(set(design_shas)) == len(design_shas)
            ),
            "design_outcomes": design_outcomes,
            "outcomes": [r["outcome"] for r in cycle_reports],
            "all_executed_ok": all(
                r["outcome"] == ok for r in cycle_reports
            ),
            "self_extension_verified": all(
                r["self_extension_verified"] for r in cycle_reports
            ),
            "self_designing": True,
            "final_lessons": lessons,
            "cycle_reports": cycle_reports,
        }
