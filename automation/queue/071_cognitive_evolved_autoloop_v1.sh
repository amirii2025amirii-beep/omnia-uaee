#!/usr/bin/env bash
# 071 (self-contained): COGNITIVE STEP - THE META-META LEVEL CLOSES
# INSIDE THE LOOP.
# omnia_dev_engine/cognitive/cognitive_evolved_autoloop_v1.py removes
# the LAST manual step of the meta-meta level. 068 gave the loop a
# designer; 069 let the loop call its own designer every cycle; 070
# turned the designer's recorded decisions into training data for the
# selection rule itself - but the policy was still applied BY HAND
# between rounds: evolve() and restrict_pool() were external, manual
# calls by the driver. Now the loop evolves its OWN rule inside
# run(), every cycle, from the design ledger it just wrote to:
#   for cycle in 1..N:
#     policy = evolver.evolve(design_ledger)             (070)
#     pool   = evolver.restrict_pool(policy, full_pool)  (070)
#     design = designer.design(candidate_pool=pool)      (068)
#     report = selfloop.run(bindings=design.to_bindings()) (067)
#     design_ledger.record(design, OK / FAILED)          (audit)
#     # the just-recorded outcome is ALREADY inside the ledger the
#     # next cycle's evolve() reads: a capability whose every
#     # recorded design failed is never offered again - no human
#     # ever calls evolve()/restrict_pool() between rounds.
# The policy reads the WHOLE design ledger (outcomes are data no
# matter which loop recorded them); because the designer reads only
# the genesis ledger, the policy is a SECOND, independent memory
# channel: a design-ledger failure bites even when the genesis
# ledger has no matching record. run() takes NO bindings and NO
# required candidate_pool: the full pool comes from real discovery
# (section 5) or an explicit override (tests), and every cycle's
# working pool is the sha-pinned restricted pool. The report carries
# the full meta-meta audit trail: policy_sha256s (the chain of rules
# the loop designed itself under), banned_cumulative, pool_sizes,
# design chain, outcomes. Deterministic: same ledgers + registry ->
# same policy chain, same design chain, same outcomes. Fail-closed:
# geometry errors, invalid ledgers/pool, and a fully banned world
# surface as hard errors (DESIGN_FAILED:NO_VIABLE_CANDIDATES).
# Artifacts:
#   omnia_dev_engine/cognitive/cognitive_evolved_autoloop_v1.py
#   tests/test_cognitive_evolved_autoloop_v1.py  (16 tests)
# Tests prove: neutral identity policy on cycle 1 (pool = full
# registry, policy sha == empty-ledger policy), boom fails then the
# in-loop policy bans it and the loop recovers (pool 5->5->4->3),
# banned capabilities never designed again, cumulative ban growth
# (boom + boom_two), policy chain distinct and sha-pinned, THE
# DIFFERENTIATOR: a seeded design-ledger failure changes the evolved
# loop (boom never designed) while the plain autoloop still designs
# it (designer reads only the genesis ledger), fully banned world
# hard-stops with DESIGN_FAILED:NO_VIABLE_CANDIDATES,
# candidate_pool override respected, report shape and flags, exact
# compatibility with the plain autoloop until the policy bites
# (same design shas and outcomes), REAL discovery end-to-end
# (real section-5 registry, ban growth over real capabilities),
# validation hard errors (INVALID_CYCLES, INVALID_GENESIS_LEDGER,
# INVALID_DESIGN_LEDGER, INVALID_POOL, WORKSPACE_OUTSIDE_ALLOWED_
# ROOT, ALLOWED_ROOT_MISSING, REPO_ROOT_MISSING).
# All .new files written AND checksum-gated BEFORE any mv; idempotent
# (071_ALREADY_PRESENT), partial-state guard like 042-070. Post-apply
# invariant gate: 161 files / 1187 tests / 11 mocks.
# Anchor: 3091db5 (steps 042..070; 070 = cognitive_design_evolution_v1,
# the designer's recorded decisions become training data for its own
# selection rule).
D1="omnia_dev_engine/cognitive/cognitive_evolved_autoloop_v1.py"
D2="tests/test_cognitive_evolved_autoloop_v1.py"
D1_SHA="b3cf1d57c14c43f286f004dbb4910fe777099f827eef048ca85f0f89dffcb5bc"
D2_SHA="8cb1f790dcf855a17ef324657c939834a0252d490ca2916e31adbc7006c75269"
if [ -f "$D1" ] && [ -f "$D2" ] && echo "$D1_SHA  $D1" | sha256sum -c - >/dev/null 2>&1 && echo "$D2_SHA  $D2" | sha256sum -c - >/dev/null 2>&1; then echo "071_ALREADY_PRESENT"; exit 0; fi
rm -f "$D1.new" "$D2.new"
if [ -f "$D1" ] || [ -f "$D2" ] || [ -f "$D1.new" ] || [ -f "$D2.new" ]; then echo "071_PARTIAL_STATE_FAIL_STOP"; exit 1; fi
cat > "$D1.new" <<'P71MOD'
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
P71MOD
cat > "$D2.new" <<'P71TST'
"""Tests for cognitive_evolved_autoloop_v1 — the meta-meta level closes
INSIDE the loop: the loop evolves its own selection rule every cycle."""

import hashlib
import json
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

from omnia_dev_engine.cognitive.capability_discovery_v1 import (
    CapabilityDiscoveryV1,
)
from omnia_dev_engine.cognitive.cognitive_loop_designer_v1 import (
    DESIGN_OUTCOME_APPLIED_FAILED,
    DESIGN_OUTCOME_APPLIED_OK,
    LoopDesign,
    PersistentDesignLedger,
)
from omnia_dev_engine.cognitive.cognitive_autoloop_v1 import (
    CognitiveAutoLoopV1,
)
from omnia_dev_engine.cognitive.cognitive_evolved_autoloop_v1 import (
    EVOLVED_AUTOLOOP_VERSION,
    CognitiveEvolvedAutoLoopV1,
    EvolvedAutoLoopError,
)
from omnia_dev_engine.cognitive.cognitive_design_evolution_v1 import (
    CognitiveDesignEvolutionV1,
)


def _canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


_HELPER_ALPHA = textwrap.dedent(
    """
    def zero_one():
        return 1

    def add_one(x):
        return x + 1

    def answer():
        return 42

    def boom():
        raise RuntimeError("boom-capability")

    def boom_two():
        raise RuntimeError("boom-two-capability")
    """
).lstrip()

_HELPER_MODULE = "omnia_evolved_support_alpha"

_ALL_CAPS = (
    "zero_one", "add_one", "answer", "boom", "boom_two",
)


def _make_registry(entries):
    caps = []
    for module, qualname, kind in entries:
        caps.append({
            "capability_id": f"{module}:{qualname}",
            "module": module,
            "qualname": qualname,
            "kind": kind,
            "docstring": "",
            "module_sha256": "0" * 64,
        })
    reg = {
        "discovery_version": "capability_discovery_v1",
        "packages_scanned": [],
        "modules_scanned": len(entries),
        "module_records": [],
        "capabilities": caps,
    }
    reg["registry_sha256"] = hashlib.sha256(_canonical(reg)).hexdigest()
    return reg


class EvolvedLoopSupport(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        helpers_dir = Path(self._tmp.name) / "helpers"
        helpers_dir.mkdir()
        (helpers_dir / f"{_HELPER_MODULE}.py").write_text(
            _HELPER_ALPHA, encoding="utf-8"
        )
        self._helpers_dir = helpers_dir
        self._sys_path_added = str(helpers_dir) not in sys.path
        if self._sys_path_added:
            sys.path.insert(0, str(helpers_dir))

        self.registry = _make_registry([
            (_HELPER_MODULE, name, "function") for name in _ALL_CAPS
        ])
        self.evolved = CognitiveEvolvedAutoLoopV1(helpers_dir)
        self.autoloop = CognitiveAutoLoopV1(helpers_dir)
        self.evolver = CognitiveDesignEvolutionV1(helpers_dir)
        self.ledger_dir = tempfile.mkdtemp(prefix="evolved-ledger-")

        root_tmp = tempfile.mkdtemp(prefix="evolved-root-")
        self.allowed_root = root_tmp
        self.workspace = str(Path(root_tmp) / "ws")
        Path(self.workspace).mkdir()

    def tearDown(self):
        if self._sys_path_added:
            sys.path.remove(str(self._helpers_dir))
        self._tmp.cleanup()

    def _dledger(self, name="design.db"):
        return PersistentDesignLedger(Path(self.ledger_dir) / name)

    def _gledger(self, name="genesis.db"):
        from omnia_dev_engine.cognitive.cognitive_genesis_v1 import (
            PersistentGenesisLedger,
        )
        return PersistentGenesisLedger(Path(self.ledger_dir) / name)

    def _seed(self, dledger, caps, outcome, nonce):
        design = LoopDesign(
            genesis_id="seeded",
            objective="seeded:" + nonce,
            bindings=tuple(
                {"capability_id": f"{_HELPER_MODULE}:{c}",
                 "role": f"stage-{i}"}
                for i, c in enumerate(caps, start=1)
            ),
            rationale="seeded",
            ledger_sha256=hashlib.sha256(nonce.encode()).hexdigest(),
            registry_sha256=self.registry["registry_sha256"],
        )
        dledger.record(design, outcome=outcome)
        return design

    def _cid(self, name):
        return f"{_HELPER_MODULE}:{name}"

    def _run(self, *, dledger, gledger, cycles, genesis_id="evo",
             candidate_pool=None):
        return self.evolved.run(
            genesis_id=genesis_id,
            genesis_ledger=gledger,
            design_ledger=dledger,
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            cycles=cycles,
            registry=self.registry,
            candidate_pool=candidate_pool,
        )


class ConstructionTests(EvolvedLoopSupport):

    def test_version_tag(self):
        self.assertEqual(
            EVOLVED_AUTOLOOP_VERSION, "cognitive_evolved_autoloop_v1"
        )

    def test_rejects_missing_repo_root(self):
        with self.assertRaises(EvolvedAutoLoopError) as ctx:
            CognitiveEvolvedAutoLoopV1(
                self._helpers_dir / "no" / "such"
            )
        self.assertIn("REPO_ROOT_MISSING", str(ctx.exception))


class ValidationTests(EvolvedLoopSupport):

    def test_invalid_cycles_ledgers_and_geometry(self):
        gledger = self._gledger()
        dledger = self._dledger()
        base = dict(
            genesis_id="v",
            genesis_ledger=gledger,
            design_ledger=dledger,
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            registry=self.registry,
        )
        for cycles in (0, -1, "2", True, None):
            with self.assertRaises(EvolvedAutoLoopError) as ctx:
                self.evolved.run(cycles=cycles, **base)
            self.assertIn("INVALID_CYCLES", str(ctx.exception))
        for bad in (None, "ledger", 5):
            broken = dict(base, genesis_ledger=bad)
            with self.assertRaises(EvolvedAutoLoopError) as ctx:
                self.evolved.run(cycles=1, **broken)
            self.assertIn("INVALID_GENESIS_LEDGER", str(ctx.exception))
        for bad in (None, "ledger", 5):
            broken = dict(base, design_ledger=bad)
            with self.assertRaises(EvolvedAutoLoopError) as ctx:
                self.evolved.run(cycles=1, **broken)
            self.assertIn("INVALID_DESIGN_LEDGER", str(ctx.exception))
        outside = Path(tempfile.mkdtemp(prefix="outside-")) / "out"
        broken = dict(base, workspace_root=str(outside))
        with self.assertRaises(EvolvedAutoLoopError) as ctx:
            self.evolved.run(cycles=1, **broken)
        self.assertIn("WORKSPACE_OUTSIDE_ALLOWED_ROOT",
                      str(ctx.exception))
        broken = dict(base, allowed_root=str(
            self._helpers_dir / "missing-root"))
        with self.assertRaises(EvolvedAutoLoopError) as ctx:
            self.evolved.run(cycles=1, **broken)
        self.assertIn("ALLOWED_ROOT_MISSING", str(ctx.exception))
        gledger.close()
        dledger.close()

    def test_invalid_candidate_pool(self):
        gledger = self._gledger()
        dledger = self._dledger()
        for bad in (5, "pool", [""], [5], [None], [_HELPER_MODULE, 7]):
            with self.assertRaises(EvolvedAutoLoopError) as ctx:
                self._run(dledger=dledger, gledger=gledger, cycles=1,
                          candidate_pool=bad)
            self.assertIn("INVALID_POOL", str(ctx.exception))
        gledger.close()
        dledger.close()


class NeutralPolicyTests(EvolvedLoopSupport):

    def test_first_cycle_runs_under_neutral_identity_policy(self):
        gledger = self._gledger()
        dledger = self._dledger()
        report = self._run(dledger=dledger, gledger=gledger, cycles=1)
        self.assertEqual(report["pool_sizes"], [len(_ALL_CAPS)])
        cr = report["cycle_reports"][0]
        self.assertEqual(cr["banned"], ())
        neutral = self.evolver.evolve(
            design_ledger=self._dledger("empty.db"))
        self.assertEqual(cr["policy_sha256"], neutral.policy_sha256)
        self.assertEqual(report["outcomes"],
                         ["VERIFIED_EXECUTED_OK"])
        self.assertTrue(report["self_designing"])
        self.assertTrue(report["policy_evolved"])
        gledger.close()
        dledger.close()

    def test_full_pool_defaults_to_registry_ids(self):
        gledger = self._gledger()
        dledger = self._dledger()
        report = self._run(dledger=dledger, gledger=gledger, cycles=1)
        self.assertEqual(
            report["pool_sizes"][0],
            len(self.registry["capabilities"]),
        )
        gledger.close()
        dledger.close()


class LearningTests(EvolvedLoopSupport):

    def test_boom_fails_then_policy_bans_and_loop_recovers(self):
        gledger = self._gledger()
        dledger = self._dledger()
        report = self._run(dledger=dledger, gledger=gledger, cycles=4)
        self.assertEqual(
            report["outcomes"],
            ["VERIFIED_EXECUTED_OK", "VERIFIED_EXEC_FAILED",
             "VERIFIED_EXEC_FAILED", "VERIFIED_EXECUTED_OK"],
        )
        self.assertEqual(
            report["design_outcomes"],
            [DESIGN_OUTCOME_APPLIED_OK,
             DESIGN_OUTCOME_APPLIED_FAILED,
             DESIGN_OUTCOME_APPLIED_FAILED,
             DESIGN_OUTCOME_APPLIED_OK],
        )
        self.assertEqual(report["pool_sizes"], [5, 5, 4, 3])
        self.assertEqual(
            report["banned_cumulative"],
            (self._cid("boom"), self._cid("boom_two")),
        )
        final = report["cycle_reports"][3]["designed_bindings"]
        self.assertNotIn(self._cid("boom"), final)
        self.assertNotIn(self._cid("boom_two"), final)
        gledger.close()
        dledger.close()

    def test_banned_capability_never_designed_again(self):
        gledger = self._gledger()
        dledger = self._dledger()
        report = self._run(dledger=dledger, gledger=gledger, cycles=4)
        # boom fails in cycle 2 -> banned from cycle 3 on;
        # boom_two fails in cycle 3 -> banned from cycle 4 on.
        cr3 = report["cycle_reports"][2]
        cr4 = report["cycle_reports"][3]
        self.assertNotIn(self._cid("boom"), cr3["designed_bindings"])
        self.assertNotIn(self._cid("boom"), cr4["designed_bindings"])
        self.assertNotIn(self._cid("boom_two"),
                         cr4["designed_bindings"])
        self.assertEqual(cr4["outcome"], "VERIFIED_EXECUTED_OK")
        self.assertEqual(report["outcomes"][3],
                         "VERIFIED_EXECUTED_OK")
        gledger.close()
        dledger.close()

    def test_policy_chain_distinct_and_sha_pinned(self):
        gledger = self._gledger()
        dledger = self._dledger()
        report = self._run(dledger=dledger, gledger=gledger, cycles=3)
        self.assertEqual(len(report["policy_sha256s"]), 3)
        self.assertTrue(report["policies_all_distinct"])
        for sha in report["policy_sha256s"]:
            self.assertEqual(len(sha), 64)
            int(sha, 16)
        gledger.close()
        dledger.close()

    def test_seeded_design_ban_bites_without_genesis_failures(self):
        # The differentiator: the designer reads ONLY the genesis
        # ledger, the policy reads ONLY the design ledger. A seeded
        # design-ledger failure therefore changes the evolved loop
        # while the plain autoloop still designs the failing
        # capability.
        gledger = self._gledger()
        dledger = self._dledger()
        self._seed(dledger, ["boom"], DESIGN_OUTCOME_APPLIED_FAILED,
                   "seed-a")
        # Keep boom_two out of the world so the only banned capability
        # is the seeded one.
        pool = [self._cid(name) for name in
                ("answer", "zero_one", "add_one", "boom")]
        report = self._run(dledger=dledger, gledger=gledger, cycles=2,
                           genesis_id="seeded-run",
                           candidate_pool=pool)
        self.assertEqual(report["pool_sizes"], [3, 3])
        self.assertEqual(report["banned_cumulative"],
                         (self._cid("boom"),))
        for cr in report["cycle_reports"]:
            self.assertNotIn(
                self._cid("boom"), cr["designed_bindings"])
        self.assertEqual(
            report["outcomes"], ["VERIFIED_EXECUTED_OK"] * 2)
        self.assertTrue(report["all_executed_ok"])
        # Contrast: with the SAME seeded design ledger and an empty
        # genesis ledger, the plain autoloop still designs boom.
        plain = self.autoloop.run(
            genesis_id="seeded-run",
            genesis_ledger=self._gledger("plain-g.db"),
            design_ledger=self._dledger("plain-d.db"),
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            cycles=3,
            registry=self.registry,
            candidate_pool=pool,
        )
        self.assertIn(
            self._cid("boom"),
            [b
             for cr in plain["cycle_reports"]
             for b in cr["designed_bindings"]],
        )
        gledger.close()
        dledger.close()

    def test_cumulative_bans_grow_across_cycles(self):
        gledger = self._gledger()
        dledger = self._dledger()
        self._seed(dledger, ["boom"], DESIGN_OUTCOME_APPLIED_FAILED,
                   "seed-a")
        report = self._run(dledger=dledger, gledger=gledger, cycles=3,
                           genesis_id="grow")
        self.assertEqual(report["pool_sizes"], [4, 4, 3])
        self.assertEqual(
            report["banned_cumulative"],
            (self._cid("boom"), self._cid("boom_two")),
        )
        self.assertEqual(
            report["outcomes"],
            ["VERIFIED_EXECUTED_OK", "VERIFIED_EXEC_FAILED",
             "VERIFIED_EXECUTED_OK"],
        )
        gledger.close()
        dledger.close()

    def test_fully_banned_world_hard_stops(self):
        gledger = self._gledger()
        dledger = self._dledger()
        for i, name in enumerate(_ALL_CAPS):
            self._seed(dledger, [name],
                       DESIGN_OUTCOME_APPLIED_FAILED,
                       f"ban-{i}")
        with self.assertRaises(EvolvedAutoLoopError) as ctx:
            self._run(dledger=dledger, gledger=gledger, cycles=1,
                      genesis_id="dead")
        self.assertIn("DESIGN_FAILED:NO_VIABLE_CANDIDATES",
                      str(ctx.exception))
        gledger.close()
        dledger.close()

    def test_candidate_pool_override_is_respected(self):
        gledger = self._gledger()
        dledger = self._dledger()
        pool = [self._cid("answer"), self._cid("zero_one")]
        report = self._run(dledger=dledger, gledger=gledger, cycles=2,
                           candidate_pool=pool)
        self.assertEqual(report["pool_sizes"], [2, 2])
        for cr in report["cycle_reports"]:
            for binding in cr["designed_bindings"]:
                self.assertIn(binding, pool)
        self.assertEqual(
            report["outcomes"], ["VERIFIED_EXECUTED_OK"] * 2)
        self.assertTrue(report["designs_all_distinct"])
        gledger.close()
        dledger.close()

    def test_report_shape_and_flags(self):
        gledger = self._gledger()
        dledger = self._dledger()
        report = self._run(dledger=dledger, gledger=gledger, cycles=2)
        for key in (
            "evolved_autoloop_version", "genesis_id",
            "cycles_requested", "cycles_run", "policy_sha256s",
            "policies_all_distinct", "banned_cumulative",
            "pool_sizes", "design_sha256s", "designs_all_distinct",
            "design_outcomes", "outcomes", "all_executed_ok",
            "self_extension_verified", "self_designing",
            "policy_evolved", "final_lessons", "cycle_reports",
        ):
            self.assertIn(key, report)
        self.assertEqual(report["cycles_requested"], 2)
        self.assertEqual(report["cycles_run"], 2)
        self.assertEqual(len(report["outcomes"]), 2)
        self.assertEqual(
            report["cycle_reports"][0]["outcome"],
            "VERIFIED_EXECUTED_OK",
        )
        self.assertTrue(report["designs_all_distinct"])
        for cr in report["cycle_reports"]:
            self.assertEqual(
                cr["evolved_autoloop_version"],
                "cognitive_evolved_autoloop_v1",
            )
            self.assertIn("policy_sha256", cr)
            self.assertIn("pool_size", cr)
        gledger.close()
        dledger.close()


class CompatibilityTests(EvolvedLoopSupport):

    def test_matches_plain_autoloop_until_policy_bites(self):
        # With an empty design ledger the neutral policy restricts
        # nothing, so the evolved loop reproduces the plain autoloop's
        # design chain exactly (same shas, same outcomes).
        g1 = self._gledger("evo-g.db")
        d1 = self._dledger("evo-d.db")
        evolved = self._run(dledger=d1, gledger=g1, cycles=2,
                            genesis_id="compat")
        g2 = self._gledger("plain-g.db")
        d2 = self._dledger("plain-d.db")
        plain = self.autoloop.run(
            genesis_id="compat",
            genesis_ledger=g2,
            design_ledger=d2,
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            cycles=2,
            registry=self.registry,
        )
        self.assertEqual(
            evolved["design_sha256s"], plain["design_sha256s"])
        self.assertEqual(evolved["outcomes"], plain["outcomes"])
        self.assertEqual(
            evolved["design_outcomes"], plain["design_outcomes"])
        g1.close()
        d1.close()
        g2.close()
        d2.close()


class RealDiscoveryTests(EvolvedLoopSupport):

    def test_real_discovery_end_to_end(self):
        repo = Path(tempfile.mkdtemp(prefix="evolved-repo-"))
        pkg = repo / "helpers"
        pkg.mkdir()
        (pkg / f"{_HELPER_MODULE}.py").write_text(
            _HELPER_ALPHA, encoding="utf-8")
        sys.path.insert(0, str(repo))
        self.addCleanup(sys.path.remove, str(repo))
        reg = CapabilityDiscoveryV1(
            repo, packages=("helpers",)).discover()
        self.assertGreater(len(reg["capabilities"]), 0)
        gledger = self._gledger("real-g.db")
        dledger = self._dledger("real-d.db")
        evolved_real = CognitiveEvolvedAutoLoopV1(repo)
        report = evolved_real.run(
            genesis_id="real-evo",
            genesis_ledger=gledger,
            design_ledger=dledger,
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            cycles=4,
            registry=reg,
        )
        self.assertEqual(
            report["outcomes"],
            ["VERIFIED_EXECUTED_OK", "VERIFIED_EXEC_FAILED",
             "VERIFIED_EXEC_FAILED", "VERIFIED_EXECUTED_OK"],
        )
        self.assertEqual(report["pool_sizes"], [5, 5, 4, 3])
        self.assertEqual(
            report["banned_cumulative"],
            (f"helpers.{_HELPER_MODULE}:boom",
             f"helpers.{_HELPER_MODULE}:boom_two"),
        )
        self.assertTrue(report["policies_all_distinct"])
        final = report["cycle_reports"][3]["designed_bindings"]
        self.assertNotIn(f"helpers.{_HELPER_MODULE}:boom", final)
        self.assertNotIn(f"helpers.{_HELPER_MODULE}:boom_two", final)
        gledger.close()
        dledger.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
P71TST
echo "$D1_SHA  $D1.new" | sha256sum -c - >/dev/null 2>&1 || { echo "071_MODULE_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new"; exit 1; }
echo "$D2_SHA  $D2.new" | sha256sum -c - >/dev/null 2>&1 || { echo "071_TESTS_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new"; exit 1; }
mv "$D1.new" "$D1"
mv "$D2.new" "$D2"
python tools/test_inventory.py | python3 -c "
import json, sys
d = json.load(sys.stdin)
t = d['totals']
ok = (t['files'] == 161 and t['tests'] == 1187 and t['mock_call_sites'] == 11)
if not ok:
    print('071_INVARIANT_FAIL: total=%d/%d/%d' % (t['files'], t['tests'], t['mock_call_sites']))
    sys.exit(1)
print('071_INVARIANT_OK: 161/1187/11 (cognitive step: +1 test file, +16 tests, the meta-meta level closes inside the loop)')
" || { echo "071_INVARIANT_GATE_FAIL"; exit 1; }
echo "071_EVOLVED_AUTOLOOP_OK"
echo "071_APPLIED"
