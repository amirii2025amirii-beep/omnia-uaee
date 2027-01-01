"""Cognitive evolved autoloop v1 — the meta-meta level closes INSIDE the loop (071).

Step 068 gave the loop a designer; step 069 let the loop call its own
designer every cycle; step 070 turned the designer's recorded decisions
into training data for the selection rule itself — but the policy was
still applied BY HAND between rounds: evolve() and restrict_pool() were
external, manual calls by the driver. This step removes the last manual
step: the loop evolves its OWN selection rule inside run(), every
cycle, from the design ledger it just wrote to.

    CognitiveEvolvedAutoLoopV1(repo_root).run(...)

    for cycle in 1..N:
        policy = evolver.evolve(design_ledger)             # 070, in-loop
        pool   = evolver.restrict_pool(policy, full_pool)  # 070, in-loop
        design = designer.design(candidate_pool=pool)      # 068
        report = selfloop.run(bindings=design.to_bindings())  # 067
        design_ledger.record(design, OK / FAILED)          # audit
        # the just-recorded outcome is ALREADY inside the ledger the
        # next cycle's evolve() reads: a capability whose every
        # recorded design failed is never offered again — no human
        # ever calls evolve()/restrict_pool() between rounds.

- The policy is computed over the WHOLE design ledger: outcomes are
  data no matter which loop recorded them; the loop's rule evolves
  from its own (and any other) recorded results. Because the designer
  reads only the genesis ledger, the policy is a SECOND, independent
  memory channel: a design-ledger failure bites even when the genesis
  ledger has no matching record.
- Zero manual pool parameters: run() takes NO bindings and NO required
  candidate_pool; the full pool comes from real discovery (section 5)
  or an explicit override (tests), and every cycle's working pool is
  the sha-pinned restricted pool.
- The report carries the full meta-meta audit trail: policy_sha256s
  (the chain of rules the loop designed itself under), banned_
  cumulative, pool_sizes, the design chain, and the outcomes.
- Deterministic: same ledgers + registry -> same policy chain, same
  design chain, same outcomes.
- Fail-closed: geometry errors, invalid ledgers/pool, and a fully
  banned world surface as hard errors (DESIGN_FAILED:NO_VIABLE_
  CANDIDATES) — the loop never guesses.
- Zero runtime coupling (jarvis untouched); own modules only.
"""


from __future__ import annotations

from pathlib import Path
from typing import Any

from omnia_dev_engine.cognitive.capability_discovery_v1 import (
    CapabilityDiscoveryV1,
)
from omnia_dev_engine.cognitive.cognitive_design_evolution_v1 import (
    CognitiveDesignEvolutionV1,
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

EVOLVED_AUTOLOOP_VERSION = "cognitive_evolved_autoloop_v1"


class EvolvedAutoLoopError(Exception):
    pass


class CognitiveEvolvedAutoLoopV1:
    """N cycles whose selection rule evolves INSIDE the loop, per cycle."""

    def __init__(self, repo_root: str | Path) -> None:
        root = Path(repo_root)
        if not root.is_dir():
            raise EvolvedAutoLoopError("REPO_ROOT_MISSING")
        self._repo_root = root
        self._loop = CognitiveSelfLoopV1(repo_root)
        self._designer = CognitiveLoopDesignerV1(repo_root)
        self._evolver = CognitiveDesignEvolutionV1(repo_root)

    # -- helpers ------------------------------------------------------

    @staticmethod
    def _workspace(
        workspace_root: str | Path, allowed_root: str | Path
    ) -> None:
        ws = Path(workspace_root)
        root = Path(allowed_root)
        if not root.is_dir():
            raise EvolvedAutoLoopError("ALLOWED_ROOT_MISSING")
        resolved_root = root.resolve()
        try:
            resolved_ws = ws.resolve()
            resolved_ws.relative_to(resolved_root)
        except ValueError as exc:
            raise EvolvedAutoLoopError(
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

    @staticmethod
    def _full_pool(
        registry: dict[str, Any],
        candidate_pool: list[str] | tuple[str, ...] | None,
    ) -> list[str]:
        if candidate_pool is None:
            return [
                c["capability_id"] for c in registry["capabilities"]
            ]
        if not isinstance(candidate_pool, (list, tuple)) or any(
            not isinstance(cid, str) or not cid for cid in candidate_pool
        ):
            raise EvolvedAutoLoopError("INVALID_POOL")
        return list(candidate_pool)

    # -- the evolved autonomous loop -----------------------------------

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
            raise EvolvedAutoLoopError("INVALID_CYCLES")
        if not isinstance(genesis_ledger, PersistentGenesisLedger):
            raise EvolvedAutoLoopError("INVALID_GENESIS_LEDGER")
        if not isinstance(design_ledger, PersistentDesignLedger):
            raise EvolvedAutoLoopError("INVALID_DESIGN_LEDGER")
        # Geometry first (hard error), then knowledge.
        self._workspace(workspace_root, allowed_root)
        registry = self._registry(registry, packages)
        full_pool = self._full_pool(registry, candidate_pool)

        cycle_reports: list[dict[str, Any]] = []
        policy_shas: list[str] = []
        design_shas: list[str] = []
        design_outcomes: list[str] = []
        pool_sizes: list[int] = []
        banned_seen: list[str] = []
        lessons: list[str] = []

        for cycle in range(1, cycles + 1):
            # 1. The loop evolves its OWN selection rule from the real
            #    design ledger (070), then applies it to the full pool.
            policy = self._evolver.evolve(design_ledger=design_ledger)
            pool = self._evolver.restrict_pool(policy, full_pool)
            policy_shas.append(policy.policy_sha256)
            pool_sizes.append(len(pool))
            for cid in policy.banned:
                if cid not in banned_seen:
                    banned_seen.append(cid)

            # 2. Design under the evolved rule (068).
            try:
                design = self._designer.design(
                    genesis_id=genesis_id,
                    ledger=genesis_ledger,
                    registry=registry,
                    candidate_pool=pool,
                    max_stages=max_stages,
                    objective_prefix=objective_prefix,
                )
            except DesignerError as exc:
                raise EvolvedAutoLoopError(
                    "DESIGN_FAILED:" + str(exc)
                ) from exc

            # 3. Run ONE real selfloop cycle with the designed bindings.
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

            # 4. Audit the design decision; the NEXT cycle's policy
            #    already sees this record — in-loop, no manual step.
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
                "evolved_autoloop_version": EVOLVED_AUTOLOOP_VERSION,
                "cycle": cycle,
                "policy_sha256": policy.policy_sha256,
                "banned": policy.banned,
                "pool_size": len(pool),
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
            "evolved_autoloop_version": EVOLVED_AUTOLOOP_VERSION,
            "genesis_id": genesis_id,
            "cycles_requested": cycles,
            "cycles_run": len(cycle_reports),
            "policy_sha256s": policy_shas,
            "policies_all_distinct": (
                len(set(policy_shas)) == len(policy_shas)
            ),
            "banned_cumulative": tuple(sorted(banned_seen)),
            "pool_sizes": pool_sizes,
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
            "policy_evolved": True,
            "final_lessons": lessons,
            "cycle_reports": cycle_reports,
        }
