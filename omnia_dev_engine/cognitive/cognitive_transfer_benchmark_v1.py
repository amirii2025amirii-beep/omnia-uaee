"""Cognitive transfer benchmark v1 — proof that learning actually
transfers (step 074).

Steps 067-073 built a stack that learns: the loop designs, executes,
records outcomes, evolves its own selection rule, persists the rule,
and gives the rule a lifecycle. But SELF-IMPROVEMENT was never PROVEN:
no experiment ever measured whether a policy learned in one world
makes a FRESH world perform BETTER than a fresh start. This step
closes that gap with a controlled experiment —
COGNITIVE_TRANSFER_BENCHMARK_V1:

    1. TRAINING   run the evolved loop (071) on the training world,
                  then evolve (070) -> policy A: the bans the loop
                  EARNED from real recorded failures.
    2. CONTROL    a fresh genesis on the transfer world with the FULL
                  pool: how well a newcomer does WITHOUT the policy.
    3. TREATED    a fresh genesis on the transfer world whose pool is
                  restricted by policy A via restrict_pool(): how well
                  a newcomer does when it ARRIVES WITH the learned
                  policy.
    4. METRIC     ok_ratio = VERIFIED_EXECUTED_OK / total outcomes per
                  arm (from the run reports, never guessed);
                  delta_ok_ratio = treated_ok_ratio -
                  control_ok_ratio; improvement_proven = delta > 0.

The benchmark is honest by construction: with a training world that
recorded NO failures, policy A is neutral, both arms run IDENTICAL
pools, and the measured delta is exactly 0.0 with improvement_proven
False — a built-in negative control proving the metric cannot be moved
by structure alone; only real failure evidence in the ledger can move
it. Transfer is measured, not asserted.

- Deterministic: canonical JSON, sorted sets; the same ledgers and
  registries yield a byte-identical report (report_sha256-pinned).
- Fail-closed: invalid cycles/registries/ledgers/workspace geometry
  are hard errors; the training policy is recomputed from the ledger,
  never trusted from the caller.
- Zero runtime coupling (jarvis untouched); own modules only.
"""


from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from omnia_dev_engine.cognitive.cognitive_design_evolution_v1 import (
    CognitiveDesignEvolutionV1,
)
from omnia_dev_engine.cognitive.cognitive_evolved_autoloop_v1 import (
    CognitiveEvolvedAutoLoopV1,
)
from omnia_dev_engine.cognitive.cognitive_genesis_v1 import (
    OUTCOME_VERIFIED_EXECUTED_OK,
    PersistentGenesisLedger,
)
from omnia_dev_engine.cognitive.cognitive_loop_designer_v1 import (
    PersistentDesignLedger,
)

TRANSFER_BENCHMARK_VERSION = "cognitive_transfer_benchmark_v1"


class BenchmarkError(Exception):
    pass


def _canonical(obj: Any) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def _ok_ratio(outcomes: list[str] | tuple[str, ...]) -> float:
    if not outcomes:
        raise BenchmarkError("EMPTY_OUTCOMES")
    ok = sum(
        1 for outcome in outcomes
        if outcome == OUTCOME_VERIFIED_EXECUTED_OK
    )
    return ok / len(outcomes)


class CognitiveTransferBenchmarkV1:
    """A/B experiment: does a learned policy transfer to a new world?"""

    def __init__(self, repo_root: str | Path) -> None:
        root = Path(repo_root)
        if not root.is_dir():
            raise BenchmarkError("REPO_ROOT_MISSING")
        self._repo_root = root

    # -- validation helpers ------------------------------------------------

    @staticmethod
    def _workspace(
        workspace_root: str | Path, allowed_root: str | Path
    ) -> None:
        ws = Path(workspace_root)
        root = Path(allowed_root)
        if not root.is_dir():
            raise BenchmarkError("ALLOWED_ROOT_MISSING")
        resolved_root = root.resolve()
        try:
            resolved_ws = ws.resolve()
            resolved_ws.relative_to(resolved_root)
        except ValueError as exc:
            raise BenchmarkError(
                "WORKSPACE_OUTSIDE_ALLOWED_ROOT:" + str(ws)
            ) from exc

    @staticmethod
    def _validate_registry(
        registry: Any, label: str
    ) -> None:
        if (
            not isinstance(registry, dict)
            or not isinstance(registry.get("capabilities"), list)
            or not registry["capabilities"]
            or not isinstance(registry.get("registry_sha256"), str)
        ):
            raise BenchmarkError("INVALID_" + label + "_REGISTRY")

    @staticmethod
    def _require_ledger(ledger: Any, kind: type) -> None:
        if not isinstance(ledger, kind):
            raise BenchmarkError("INVALID_LEDGER")

    # -- the experiment -----------------------------------------------------

    def run(
        self,
        *,
        training_genesis_ledger: PersistentGenesisLedger,
        training_design_ledger: PersistentDesignLedger,
        control_genesis_ledger: PersistentGenesisLedger,
        control_design_ledger: PersistentDesignLedger,
        treated_genesis_ledger: PersistentGenesisLedger,
        treated_design_ledger: PersistentDesignLedger,
        workspace_root: str | Path,
        allowed_root: str | Path,
        training_registry: dict[str, Any],
        transfer_registry: dict[str, Any],
        cycles: int = 2,
    ) -> dict[str, Any]:
        """Train on one world, then A/B the policy on a fresh world."""
        if (
            not isinstance(cycles, int)
            or isinstance(cycles, bool)
            or cycles < 1
        ):
            raise BenchmarkError("INVALID_CYCLES")
        self._validate_registry(training_registry, "TRAINING")
        self._validate_registry(transfer_registry, "TRANSFER")
        self._require_ledger(
            training_genesis_ledger, PersistentGenesisLedger)
        self._require_ledger(
            training_design_ledger, PersistentDesignLedger)
        self._require_ledger(
            control_genesis_ledger, PersistentGenesisLedger)
        self._require_ledger(
            control_design_ledger, PersistentDesignLedger)
        self._require_ledger(
            treated_genesis_ledger, PersistentGenesisLedger)
        self._require_ledger(
            treated_design_ledger, PersistentDesignLedger)
        self._workspace(workspace_root, allowed_root)

        loop = CognitiveEvolvedAutoLoopV1(self._repo_root)
        evolver = CognitiveDesignEvolutionV1(self._repo_root)

        # 1. TRAINING: run the loop, then evolve policy A from the
        #    ledger the run just wrote to — the bans are EARNED.
        training_run = loop.run(
            genesis_id="transfer-training",
            genesis_ledger=training_genesis_ledger,
            design_ledger=training_design_ledger,
            workspace_root=workspace_root,
            allowed_root=allowed_root,
            cycles=cycles,
            registry=training_registry,
        )
        policy_a = evolver.evolve(
            design_ledger=training_design_ledger
        )

        transfer_pool = [
            c["capability_id"]
            for c in transfer_registry["capabilities"]
        ]
        control_pool = list(transfer_pool)
        treated_pool = list(
            evolver.restrict_pool(policy_a, transfer_pool)
        )

        # 2. CONTROL: a fresh newcomer with the FULL pool.
        control_run = loop.run(
            genesis_id="transfer-control",
            genesis_ledger=control_genesis_ledger,
            design_ledger=control_design_ledger,
            workspace_root=workspace_root,
            allowed_root=allowed_root,
            cycles=cycles,
            registry=transfer_registry,
            candidate_pool=control_pool,
        )

        # 3. TREATED: a fresh newcomer ARRIVING WITH policy A.
        treated_run = loop.run(
            genesis_id="transfer-treated",
            genesis_ledger=treated_genesis_ledger,
            design_ledger=treated_design_ledger,
            workspace_root=workspace_root,
            allowed_root=allowed_root,
            cycles=cycles,
            registry=transfer_registry,
            candidate_pool=treated_pool,
        )

        # 4. METRIC: measured from the run reports.
        control_ratio = _ok_ratio(control_run["outcomes"])
        treated_ratio = _ok_ratio(treated_run["outcomes"])
        delta = treated_ratio - control_ratio
        banned_transferred = tuple(sorted(
            set(policy_a.banned) & set(transfer_pool)
        ))

        report: dict[str, Any] = {
            "benchmark_version": TRANSFER_BENCHMARK_VERSION,
            "cycles": cycles,
            "training_policy_sha256": policy_a.policy_sha256,
            "training_banned": tuple(sorted(policy_a.banned)),
            "training_outcomes": tuple(training_run["outcomes"]),
            "banned_transferred": banned_transferred,
            "policy_transferred": True,
            "control_pool_size": len(control_pool),
            "treated_pool_size": len(treated_pool),
            "control": {
                "outcomes": tuple(control_run["outcomes"]),
                "designed_bindings": [
                    cid
                    for cr in control_run["cycle_reports"]
                    for cid in cr["designed_bindings"]
                ],
                "ok_ratio": control_ratio,
            },
            "treated": {
                "outcomes": tuple(treated_run["outcomes"]),
                "designed_bindings": [
                    cid
                    for cr in treated_run["cycle_reports"]
                    for cid in cr["designed_bindings"]
                ],
                "ok_ratio": treated_ratio,
            },
            "delta_ok_ratio": delta,
            "improvement_proven": delta > 0,
        }
        report["report_sha256"] = hashlib.sha256(
            _canonical(report)
        ).hexdigest()
        return report
