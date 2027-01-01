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
