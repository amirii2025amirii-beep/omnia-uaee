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
