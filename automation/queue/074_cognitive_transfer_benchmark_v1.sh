#!/usr/bin/env bash
# 074 (self-contained): COGNITIVE STEP - PROOF THAT LEARNING ACTUALLY
# TRANSFERS (controlled transfer benchmark with a delta ok-ratio).
# Steps 067-073 built a stack that learns: the loop designs,
# executes, records outcomes, evolves its own selection rule,
# persists the rule, and gives the rule a lifecycle. But
# SELF-IMPROVEMENT was never PROVEN: no experiment ever measured
# whether a policy learned in one world makes a FRESH world perform
# BETTER than a fresh start. cognitive_transfer_benchmark_v1 closes
# that gap with a controlled A/B experiment:
#   1. TRAINING  run the evolved loop (071) on the training world,
#      then evolve (070) -> policy A: the bans the loop EARNED from
#      real recorded failures.
#   2. CONTROL   a fresh genesis on the transfer world with the
#      FULL pool: how well a newcomer does WITHOUT the policy.
#   3. TREATED   a fresh genesis on the transfer world whose pool
#      is restricted by policy A via restrict_pool(): how well a
#      newcomer does when it ARRIVES WITH the learned policy.
#   4. METRIC    ok_ratio = VERIFIED_EXECUTED_OK / total outcomes
#      per arm (measured from the run reports, never guessed);
#      delta_ok_ratio = treated_ok_ratio - control_ok_ratio;
#      improvement_proven = delta > 0.
# The benchmark is honest by construction: with a training world
# that recorded NO failures, policy A is neutral, both arms run
# IDENTICAL pools, and the measured delta is exactly 0.0 with
# improvement_proven False - a built-in negative control proving
# the metric cannot be moved by structure alone; only real failure
# evidence in the ledger can move it. Transfer is measured, not
# asserted.
# Artifacts:
#   omnia_dev_engine/cognitive/cognitive_transfer_benchmark_v1.py
#   tests/test_cognitive_transfer_benchmark_v1.py  (16 tests)
# Tests prove: version tag, REPO_ROOT_MISSING, invalid cycles /
# training+transfer registries / all six ledgers / workspace
# geometry, the full experiment end-to-end (control [FAILED, OK]
# -> 0.5, treated [OK, OK] -> 1.0, delta 0.5, improvement_proven
# True, banned_transferred is the earned-ban intersection,
# treated designs never use banned capabilities while the control
# demonstrably pays the training overhead), determinism (two runs
# -> byte-identical reports incl. report_sha256), the negative
# control (failure-free training world -> neutral policy ->
# identical pools -> delta exactly 0.0, improvement_proven
# False), single-cycle benchmarks, report sha-pinning (any
# content mutation breaks the pin), training policy sha equality
# with a fresh evolution, and report structure/types.
# All .new files written AND checksum-gated BEFORE any mv; idempotent
# (074_ALREADY_PRESENT), partial-state guard like 042-073. Post-apply
# invariant gate: 164 files / 1244 tests / 11 mocks.
# Anchor: 940c3ff (steps 042..073; 073 =
# cognitive_policy_lifecycle_v1, policies age, forget, and
# re-earn their knowledge).
D1="omnia_dev_engine/cognitive/cognitive_transfer_benchmark_v1.py"
D2="tests/test_cognitive_transfer_benchmark_v1.py"
D1_SHA="451b5201f95d18fd9c423cb6c62cee11a9addd9bd7f677f88adc9cbb4f94c52c"
D2_SHA="c37fe6102ea9e70b18dd8534e2a66ce990e2c31dfdb45182aa572d052a34e14b"
if [ -f "$D1" ] && [ -f "$D2" ] && echo "$D1_SHA  $D1" | sha256sum -c - >/dev/null 2>&1 && echo "$D2_SHA  $D2" | sha256sum -c - >/dev/null 2>&1; then echo "074_ALREADY_PRESENT"; exit 0; fi
rm -f "$D1.new" "$D2.new"
if [ -f "$D1" ] || [ -f "$D2" ] || [ -f "$D1.new" ] || [ -f "$D2.new" ]; then echo "074_PARTIAL_STATE_FAIL_STOP"; exit 1; fi
cat > "$D1.new" <<'P74MOD'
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
P74MOD
cat > "$D2.new" <<'P74TST'
"""Tests for cognitive_transfer_benchmark_v1 — a controlled A/B
experiment proving (or refuting) that a policy learned in one world
improves performance in a fresh world (delta ok-ratio)."""

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

from omnia_dev_engine.cognitive.cognitive_design_evolution_v1 import (
    CognitiveDesignEvolutionV1,
)
from omnia_dev_engine.cognitive.cognitive_genesis_v1 import (
    PersistentGenesisLedger,
)
from omnia_dev_engine.cognitive.cognitive_loop_designer_v1 import (
    PersistentDesignLedger,
)
from omnia_dev_engine.cognitive.cognitive_transfer_benchmark_v1 import (
    TRANSFER_BENCHMARK_VERSION,
    BenchmarkError,
    CognitiveTransferBenchmarkV1,
)


def _canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


_HELPER_ALPHA = (
    "def a_boom():\n"
    "    raise RuntimeError(\"a-boom-capability\")\n"
    "\n"
    "def aa_boom():\n"
    "    raise RuntimeError(\"aa-boom-capability\")\n"
    "\n"
    "def add_one(x):\n"
    "    return x + 1\n"
    "\n"
    "def answer():\n"
    "    return 42\n"
    "\n"
    "def zero_one():\n"
    "    return 1\n"
)

_HELPER_MODULE = "omnia_transfer_benchmark_support_alpha"

# a_boom is alphabetically FIRST among the zero-arg capabilities, so a
# full-pool control hits it in cycle 1 (designer _pick sorts by
# (untried, failures, uses, cid)).
_ALL_CAPS = ("a_boom", "add_one", "answer", "zero_one")
_GOOD_CAPS = ("add_one", "answer", "zero_one")
_ALL_WITH_EXTRA = ("aa_boom", "a_boom", "add_one", "answer",
                   "zero_one")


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


class BenchmarkSupport(unittest.TestCase):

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

        self.benchmark = CognitiveTransferBenchmarkV1(helpers_dir)
        self.evolver = CognitiveDesignEvolutionV1(helpers_dir)
        self.ledger_dir = Path(self._tmp.name) / "ledgers"
        self.ledger_dir.mkdir()
        self._seq = 0

        root_tmp = Path(self._tmp.name) / "root"
        (root_tmp / "ws").mkdir(parents=True)
        self.allowed_root = str(root_tmp)
        self.workspace = str(root_tmp / "ws")

    def tearDown(self):
        if self._sys_path_added:
            sys.path.remove(str(self._helpers_dir))
        self._tmp.cleanup()

    def _cid(self, name):
        return f"{_HELPER_MODULE}:{name}"

    def _reg(self, names=_ALL_CAPS):
        return _make_registry(
            [(_HELPER_MODULE, n, "function") for n in names]
        )

    def _gledger(self, name):
        return PersistentGenesisLedger(self.ledger_dir / name)

    def _dledger(self, name):
        return PersistentDesignLedger(self.ledger_dir / name)

    def _fresh_ledgers(self, tag):
        """Six distinct, deterministic ledgers for one experiment.

        Ledger paths are unique PER benchmark run: the persistent
        ledgers keep their recorded history, so reusing a path would
        leak one run's evidence into the next.
        """
        return dict(
            training_genesis_ledger=self._gledger(f"tg-{tag}.db"),
            training_design_ledger=self._dledger(f"td-{tag}.db"),
            control_genesis_ledger=self._gledger(f"cg-{tag}.db"),
            control_design_ledger=self._dledger(f"cd-{tag}.db"),
            treated_genesis_ledger=self._gledger(f"xg-{tag}.db"),
            treated_design_ledger=self._dledger(f"xd-{tag}.db"),
        )

    def _base(self, *, training="DEFAULT", transfer="DEFAULT",
              cycles=2):
        # DEFAULT training world = the failing world the policy is
        # learned in; DEFAULT transfer world = the same capability
        # set (a fresh world with fresh ledgers).
        training_registry = (
            self._reg(_ALL_CAPS) if training == "DEFAULT"
            else training
        )
        transfer_registry = (
            self._reg(_ALL_CAPS) if transfer == "DEFAULT"
            else transfer
        )
        self._seq += 1
        tag = str(self._seq)
        root_tmp = Path(self._tmp.name) / f"root-{tag}"
        (root_tmp / "ws").mkdir(parents=True)
        return dict(
            self._fresh_ledgers(tag),
            workspace_root=str(root_tmp / "ws"),
            allowed_root=str(root_tmp),
            training_registry=training_registry,
            transfer_registry=transfer_registry,
            cycles=cycles,
        )

    def _close(self, **ledgers):
        for ledger in ledgers.values():
            if isinstance(
                ledger, (PersistentGenesisLedger, PersistentDesignLedger)
            ):
                ledger.close()


class ConstructionTests(BenchmarkSupport):

    def test_version_tag(self):
        self.assertEqual(
            TRANSFER_BENCHMARK_VERSION,
            "cognitive_transfer_benchmark_v1",
        )

    def test_rejects_missing_repo_root(self):
        with self.assertRaises(BenchmarkError) as ctx:
            CognitiveTransferBenchmarkV1(
                self._helpers_dir / "no" / "such"
            )
        self.assertIn("REPO_ROOT_MISSING", str(ctx.exception))


class ValidationTests(BenchmarkSupport):

    def test_invalid_cycles(self):
        for cycles in (0, -1, "2", True, 2.0, None):
            base = self._base(cycles=cycles)
            with self.assertRaises(BenchmarkError) as ctx:
                self.benchmark.run(**base)
            self.assertIn("INVALID_CYCLES", str(ctx.exception))
            self._close(**base)

    def test_invalid_training_registry(self):
        bad_registries = (
            None, "reg", 5,
            {},
            {"capabilities": [], "registry_sha256": "a"},
            {"capabilities": [
                {"capability_id": "x", "module": "m",
                 "qualname": "q", "kind": "function",
                 "docstring": "", "module_sha256": "0" * 64},
            ]},
        )
        for bad in bad_registries:
            base = self._base()
            base["training_registry"] = bad
            with self.assertRaises(BenchmarkError) as ctx:
                self.benchmark.run(**base)
            self.assertIn("INVALID_TRAINING_REGISTRY",
                          str(ctx.exception))
            self._close(**base)

    def test_invalid_transfer_registry(self):
        for bad in (None, "reg", 5, {}, {"registry_sha256": 7}):
            base = self._base()
            base["transfer_registry"] = bad
            with self.assertRaises(BenchmarkError) as ctx:
                self.benchmark.run(**base)
            self.assertIn("INVALID_TRANSFER_REGISTRY",
                          str(ctx.exception))
            self._close(**base)

    def test_invalid_ledgers(self):
        for key in (
            "training_genesis_ledger",
            "training_design_ledger",
            "control_genesis_ledger",
            "control_design_ledger",
            "treated_genesis_ledger",
            "treated_design_ledger",
        ):
            base = self._base()
            base[key] = "ledger"
            with self.assertRaises(BenchmarkError) as ctx:
                self.benchmark.run(**base)
            self.assertIn("INVALID_LEDGER", str(ctx.exception))
            self._close(**base)

    def test_invalid_workspace_geometry(self):
        outside = Path(self._tmp.name) / "outside" / "ws"
        outside.mkdir(parents=True)
        base = self._base()
        base["workspace_root"] = str(outside)
        with self.assertRaises(BenchmarkError) as ctx:
            self.benchmark.run(**base)
        self.assertIn("WORKSPACE_OUTSIDE_ALLOWED_ROOT",
                      str(ctx.exception))
        self._close(**base)
        base = self._base()
        base["allowed_root"] = str(self._helpers_dir / "missing")
        with self.assertRaises(BenchmarkError) as ctx:
            self.benchmark.run(**base)
        self.assertIn("ALLOWED_ROOT_MISSING", str(ctx.exception))
        self._close(**base)


class EndToEndTests(BenchmarkSupport):

    def test_learned_policy_improves_transfer_ok_ratio(self):
        # Training on the failing world earns bans; the treated
        # newcomer arrives WITH them and beats the control.
        base = self._base()
        report = self.benchmark.run(**base)
        self._close(**base)

        self.assertEqual(report["benchmark_version"],
                         TRANSFER_BENCHMARK_VERSION)
        # TRAINING: the failure is real and recorded.
        self.assertEqual(
            report["training_banned"],
            (self._cid("a_boom"), self._cid("add_one")),
        )
        # TRANSFER: the earned bans ride along.
        self.assertTrue(report["policy_transferred"])
        self.assertEqual(
            report["banned_transferred"],
            (self._cid("a_boom"), self._cid("add_one")),
        )
        self.assertEqual(report["control_pool_size"], 4)
        self.assertEqual(report["treated_pool_size"], 2)
        # METRIC: control [FAILED, OK] -> 0.5, treated [OK, OK] -> 1.0.
        self.assertEqual(
            report["control"]["outcomes"],
            ("VERIFIED_EXEC_FAILED", "VERIFIED_EXECUTED_OK"),
        )
        self.assertEqual(report["control"]["ok_ratio"], 0.5)
        self.assertEqual(
            report["treated"]["outcomes"],
            ("VERIFIED_EXECUTED_OK", "VERIFIED_EXECUTED_OK"),
        )
        self.assertEqual(report["treated"]["ok_ratio"], 1.0)
        self.assertEqual(report["delta_ok_ratio"], 0.5)
        self.assertTrue(report["improvement_proven"])

    def test_determinism_two_runs_identical_reports(self):
        base1 = self._base()
        report1 = self.benchmark.run(**base1)
        self._close(**base1)
        base2 = self._base()
        report2 = self.benchmark.run(**base2)
        self._close(**base2)
        self.assertEqual(report1, report2)
        self.assertEqual(
            report1["report_sha256"], report2["report_sha256"]
        )

    def test_negative_control_neutral_policy_moves_nothing(self):
        # A training world with NO recorded failures -> neutral policy
        # -> identical pools -> delta exactly 0.0. The metric cannot
        # be moved by structure alone.
        base = self._base(training=self._reg(_GOOD_CAPS))
        report = self.benchmark.run(**base)
        self._close(**base)
        self.assertEqual(report["training_banned"], ())
        self.assertEqual(report["banned_transferred"], ())
        self.assertEqual(
            report["control_pool_size"], report["treated_pool_size"]
        )
        self.assertEqual(report["control"]["outcomes"],
                         report["treated"]["outcomes"])
        self.assertEqual(report["delta_ok_ratio"], 0.0)
        self.assertFalse(report["improvement_proven"])

    def test_banned_transferred_is_intersection_only(self):
        # A ban earned on a capability absent from the transfer world
        # does NOT count as transferred.
        training = self._reg(_ALL_WITH_EXTRA)
        base = self._base(training=training)
        report = self.benchmark.run(**base)
        self._close(**base)
        self.assertIn(self._cid("aa_boom"),
                      report["training_banned"])
        self.assertNotIn(self._cid("aa_boom"),
                         report["banned_transferred"])
        self.assertIn(self._cid("add_one"),
                      report["banned_transferred"])
        self.assertTrue(report["improvement_proven"])

    def test_treated_design_never_uses_banned_capabilities(self):
        base = self._base()
        report = self.benchmark.run(**base)
        self._close(**base)
        banned = set(report["banned_transferred"])
        for cid in report["treated"]["designed_bindings"]:
            self.assertNotIn(cid, banned)
        # And the control DID touch the banned capability: that is
        # exactly the training overhead the treated arm avoids.
        self.assertIn(self._cid("a_boom"),
                      report["control"]["designed_bindings"])

    def test_single_cycle_benchmark(self):
        base = self._base(cycles=1)
        report = self.benchmark.run(**base)
        self._close(**base)
        self.assertEqual(report["cycles"], 1)
        self.assertEqual(len(report["control"]["outcomes"]), 1)
        self.assertEqual(len(report["treated"]["outcomes"]), 1)
        self.assertEqual(report["control"]["ok_ratio"], 0.0)
        self.assertEqual(report["treated"]["ok_ratio"], 1.0)
        self.assertEqual(report["delta_ok_ratio"], 1.0)
        self.assertTrue(report["improvement_proven"])


class ReportIntegrityTests(BenchmarkSupport):

    def test_report_sha_pinned(self):
        base = self._base()
        report = self.benchmark.run(**base)
        self._close(**base)
        expected = dict(report)
        sha = expected.pop("report_sha256")
        self.assertEqual(
            hashlib.sha256(_canonical(expected)).hexdigest(), sha
        )
        # Any content mutation breaks the pin.
        expected["delta_ok_ratio"] = 99.0
        self.assertNotEqual(
            hashlib.sha256(_canonical(expected)).hexdigest(), sha
        )

    def test_training_policy_sha_matches_fresh_evolution(self):
        base = self._base()
        report = self.benchmark.run(**base)
        training_design = base["training_design_ledger"]
        recomputed = self.evolver.evolve(
            design_ledger=training_design)
        self._close(**base)
        self.assertEqual(
            report["training_policy_sha256"],
            recomputed.policy_sha256,
        )

    def test_report_structure_and_types(self):
        base = self._base()
        report = self.benchmark.run(**base)
        self._close(**base)
        for key in (
            "benchmark_version", "cycles", "training_policy_sha256",
            "training_banned", "training_outcomes",
            "banned_transferred", "policy_transferred",
            "control_pool_size", "treated_pool_size", "control",
            "treated", "delta_ok_ratio", "improvement_proven",
            "report_sha256",
        ):
            self.assertIn(key, report)
        self.assertIsInstance(report["improvement_proven"], bool)
        self.assertNotIsInstance(report["cycles"], bool)
        self.assertIsInstance(report["delta_ok_ratio"], float)
        self.assertEqual(len(report["report_sha256"]), 64)


if __name__ == "__main__":
    unittest.main(verbosity=2)
P74TST
echo "$D1_SHA  $D1.new" | sha256sum -c - >/dev/null 2>&1 || { echo "074_MODULE_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new"; exit 1; }
echo "$D2_SHA  $D2.new" | sha256sum -c - >/dev/null 2>&1 || { echo "074_TESTS_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new"; exit 1; }
mv "$D1.new" "$D1"
mv "$D2.new" "$D2"
python tools/test_inventory.py | python3 -c "
import json, sys
d = json.load(sys.stdin)
t = d['totals']
ok = (t['files'] == 164 and t['tests'] == 1244 and t['mock_call_sites'] == 11)
if not ok:
    print('074_INVARIANT_FAIL: total=%d/%d/%d' % (t['files'], t['tests'], t['mock_call_sites']))
    sys.exit(1)
print('074_INVARIANT_OK: 164/1244/11 (cognitive step: +16 tests, transfer of learning is measured, not asserted)')
" || { echo "074_INVARIANT_GATE_FAIL"; exit 1; }
echo "074_TRANSFER_BENCHMARK_OK"
echo "074_APPLIED"
