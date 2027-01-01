"""Tests for cognitive_autoloop_v1 — the fully self-designing loop."""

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
from omnia_dev_engine.cognitive.cognitive_genesis_v1 import (
    OUTCOME_VERIFIED_EXEC_FAILED,
    OUTCOME_VERIFIED_EXECUTED_OK,
    GenesisManifest,
    PersistentGenesisLedger,
)
from omnia_dev_engine.cognitive.cognitive_loop_designer_v1 import (
    DESIGN_OUTCOME_APPLIED_FAILED,
    DESIGN_OUTCOME_APPLIED_OK,
    PersistentDesignLedger,
)
from omnia_dev_engine.cognitive.cognitive_autoloop_v1 import (
    AUTOLOOP_VERSION,
    AutoLoopError,
    CognitiveAutoLoopV1,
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
    """
).lstrip()

_HELPER_MODULE = "omnia_autoloop_support_alpha"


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


class AutoLoopSupport(unittest.TestCase):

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
            (_HELPER_MODULE, "zero_one", "function"),
            (_HELPER_MODULE, "add_one", "function"),
            (_HELPER_MODULE, "answer", "function"),
            (_HELPER_MODULE, "boom", "function"),
        ])
        self.autoloop = CognitiveAutoLoopV1(helpers_dir)
        self.ledger_dir = tempfile.mkdtemp(prefix="autoloop-ledger-")

        root_tmp = tempfile.mkdtemp(prefix="autoloop-root-")
        self.allowed_root = root_tmp
        self.workspace = str(Path(root_tmp) / "ws")
        Path(self.workspace).mkdir()

    def tearDown(self):
        if self._sys_path_added:
            sys.path.remove(str(self._helpers_dir))
        self._tmp.cleanup()

    def _gledger(self, name="genesis.db"):
        return PersistentGenesisLedger(Path(self.ledger_dir) / name)

    def _dledger(self, name="design.db"):
        return PersistentDesignLedger(Path(self.ledger_dir) / name)

    def _seed_failure(self, ledger, genesis_id, revision, caps):
        stages = tuple(
            {
                "stage": i,
                "role": f"stage-{i}",
                "capability_id": cid,
                "module": cid.split(":")[0],
                "qualname": cid.split(":")[1],
                "kind": "function",
                "module_sha256": "0" * 64,
            }
            for i, cid in enumerate(caps, start=1)
        )
        manifest = GenesisManifest(
            genesis_id=genesis_id,
            revision=revision,
            objective="seeded",
            registry_sha256=self.registry["registry_sha256"],
            stages=stages,
        )
        ledger.record(
            manifest=manifest,
            generated_sha256="1" * 64,
            outcome=OUTCOME_VERIFIED_EXEC_FAILED,
            error="seeded failure",
        )


class ConstructionTests(AutoLoopSupport):

    def test_version_tag(self):
        self.assertEqual(AUTOLOOP_VERSION, "cognitive_autoloop_v1")

    def test_rejects_missing_repo_root(self):
        with self.assertRaises(AutoLoopError) as ctx:
            CognitiveAutoLoopV1(self._helpers_dir / "no" / "such")
        self.assertIn("REPO_ROOT_MISSING", str(ctx.exception))


class ValidationTests(AutoLoopSupport):

    def _run(self, **overrides):
        kwargs = dict(
            genesis_id="g",
            genesis_ledger=self._gledger(),
            design_ledger=self._dledger(),
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            cycles=1,
            registry=self.registry,
        )
        kwargs.update(overrides)
        return self.autoloop.run(**kwargs)

    def test_rejects_invalid_cycles(self):
        for bad in (0, -1, "2", 1.5, True):
            with self.assertRaises(AutoLoopError) as ctx:
                self._run(cycles=bad)
            self.assertIn("INVALID_CYCLES", str(ctx.exception))

    def test_rejects_invalid_genesis_ledger(self):
        for bad in (None, "ledger", 5):
            with self.assertRaises(AutoLoopError) as ctx:
                self._run(genesis_ledger=bad)
            self.assertIn("INVALID_GENESIS_LEDGER", str(ctx.exception))

    def test_rejects_invalid_design_ledger(self):
        for bad in (None, "ledger", 5):
            with self.assertRaises(AutoLoopError) as ctx:
                self._run(design_ledger=bad)
            self.assertIn("INVALID_DESIGN_LEDGER", str(ctx.exception))

    def test_geometry_workspace_outside_allowed_root_is_hard_error(self):
        outside = tempfile.mkdtemp(prefix="autoloop-outside-")
        with self.assertRaises(AutoLoopError) as ctx:
            self._run(workspace_root=outside)
        self.assertIn("WORKSPACE_OUTSIDE_ALLOWED_ROOT", str(ctx.exception))

    def test_geometry_allowed_root_missing_is_hard_error(self):
        with self.assertRaises(AutoLoopError) as ctx:
            self._run(
                allowed_root=self.allowed_root + "/no/such/dir")
        self.assertIn("ALLOWED_ROOT_MISSING", str(ctx.exception))


class AutonomousRunTests(AutoLoopSupport):

    def test_three_cycles_no_manual_bindings(self):
        gledger = self._gledger()
        dledger = self._dledger()
        report = self.autoloop.run(
            genesis_id="auto",
            genesis_ledger=gledger,
            design_ledger=dledger,
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            cycles=3,
            registry=self.registry,
        )
        # Cycle 1: exploration picks 'answer' (zero-arg, untried, first
        # by id). Cycle 2: 'boom' (untried zero-arg) -> fails. Cycle 3:
        # boom excluded -> 'zero_one'.
        self.assertEqual(report["cycles_run"], 3)
        self.assertEqual(
            report["outcomes"],
            [OUTCOME_VERIFIED_EXECUTED_OK,
             OUTCOME_VERIFIED_EXEC_FAILED,
             OUTCOME_VERIFIED_EXECUTED_OK],
        )
        self.assertEqual(report["design_outcomes"],
                         ["DESIGN_APPLIED_OK",
                          "DESIGN_APPLIED_FAILED",
                          "DESIGN_APPLIED_OK"])
        self.assertTrue(report["designs_all_distinct"])
        self.assertTrue(report["self_designing"])
        self.assertFalse(report["all_executed_ok"])
        # The failed capability is data: excluded afterwards.
        first = report["cycle_reports"][0]["designed_bindings"]
        second = report["cycle_reports"][1]["designed_bindings"]
        third = report["cycle_reports"][2]["designed_bindings"]
        self.assertNotIn(f"{_HELPER_MODULE}:boom", first)
        self.assertEqual(
            second[0], f"{_HELPER_MODULE}:boom")
        self.assertNotIn(f"{_HELPER_MODULE}:boom", third)
        self.assertIn("boom-capability", " ".join(
            report["final_lessons"]))
        gledger.close(); dledger.close()

    def test_design_ledger_records_every_decision(self):
        gledger = self._gledger()
        dledger = self._dledger()
        report = self.autoloop.run(
            genesis_id="audit",
            genesis_ledger=gledger,
            design_ledger=dledger,
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            cycles=2,
            registry=self.registry,
        )
        rows = dledger.list_designs("audit")
        self.assertEqual(len(rows), 2)
        self.assertEqual(
            [r["design_sha256"] for r in rows],
            report["design_sha256s"],
        )
        self.assertEqual(
            [r["outcome"] for r in rows],
            report["design_outcomes"],
        )
        self.assertEqual(rows[0]["objective"],
                         report["cycle_reports"][0]["objective"])
        gledger.close(); dledger.close()

    def test_successful_run_self_extension_verified(self):
        report = self.autoloop.run(
            genesis_id="ext",
            genesis_ledger=self._gledger(),
            design_ledger=self._dledger(),
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            cycles=1,
            registry=self.registry,
            candidate_pool=[
                f"{_HELPER_MODULE}:answer",
                f"{_HELPER_MODULE}:add_one",
            ],
        )
        self.assertEqual(report["outcomes"],
                         [OUTCOME_VERIFIED_EXECUTED_OK])
        self.assertTrue(report["all_executed_ok"])
        self.assertTrue(report["self_extension_verified"])
        new_cap = report["cycle_reports"][0]["new_capability_id"]
        self.assertTrue(
            new_cap.startswith("generated.genesis_ext_r0:"))
        self.assertEqual(
            report["cycle_reports"][0]["designed_bindings"],
            [f"{_HELPER_MODULE}:answer",
             f"{_HELPER_MODULE}:add_one"],
        )

    def test_deterministic_design_chain(self):
        digests = []
        for name in ("a", "b"):
            gledger = self._gledger(name + ".db")
            dledger = self._dledger(name + ".db")
            report = self.autoloop.run(
                genesis_id="det",
                genesis_ledger=gledger,
                design_ledger=dledger,
                workspace_root=self.workspace,
                allowed_root=self.allowed_root,
                cycles=2,
                registry=self.registry,
                candidate_pool=[
                    f"{_HELPER_MODULE}:answer",
                    f"{_HELPER_MODULE}:add_one",
                ],
            )
            digests.append(report["design_sha256s"])
            gledger.close(); dledger.close()
        self.assertEqual(digests[0], digests[1])

    def test_no_viable_candidates_surfaces_as_design_failed(self):
        gledger = self._gledger()
        # Every zero-arg candidate failed before the loop even started.
        self._seed_failure(gledger, "hist", 0,
                           [f"{_HELPER_MODULE}:answer"])
        self._seed_failure(gledger, "hist", 1,
                           [f"{_HELPER_MODULE}:zero_one"])
        self._seed_failure(gledger, "hist", 2,
                           [f"{_HELPER_MODULE}:boom"])
        with self.assertRaises(AutoLoopError) as ctx:
            self.autoloop.run(
                genesis_id="dead",
                genesis_ledger=gledger,
                design_ledger=self._dledger(),
                workspace_root=self.workspace,
                allowed_root=self.allowed_root,
                cycles=1,
                registry=self.registry,
            )
        self.assertIn("DESIGN_FAILED:NO_VIABLE_CANDIDATES",
                      str(ctx.exception))
        gledger.close()

    def test_explicit_candidate_pool_restricts_the_world(self):
        report = self.autoloop.run(
            genesis_id="pool",
            genesis_ledger=self._gledger(),
            design_ledger=self._dledger(),
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            cycles=2,
            registry=self.registry,
            candidate_pool=[
                f"{_HELPER_MODULE}:zero_one",
                f"{_HELPER_MODULE}:add_one",
            ],
        )
        for cr in report["cycle_reports"]:
            for cid in cr["designed_bindings"]:
                self.assertIn(cid, (
                    f"{_HELPER_MODULE}:zero_one",
                    f"{_HELPER_MODULE}:add_one",
                ))
        self.assertEqual(report["outcomes"],
                         [OUTCOME_VERIFIED_EXECUTED_OK] * 2)

    def test_real_discovery_packages_mode(self):
        # No injected registry: the REAL AST scanner over a real tree.
        repo = Path(tempfile.mkdtemp(prefix="autoloop-repo-"))
        pkg = repo / "helpers"
        pkg.mkdir()
        (pkg / f"{_HELPER_MODULE}.py").write_text(
            _HELPER_ALPHA, encoding="utf-8")
        sys.path.insert(0, str(repo))
        self.addCleanup(sys.path.remove, str(repo))
        autoloop = CognitiveAutoLoopV1(repo)
        report = autoloop.run(
            genesis_id="real",
            genesis_ledger=self._gledger("real.db"),
            design_ledger=self._dledger("real.db"),
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            cycles=1,
            packages=("helpers",),
        )
        # 'answer' is the first untried zero-arg candidate
        # alphabetically ('add_one' is positional; 'answer' < 'boom'):
        # a full successful self-extending cycle over a REAL discovery
        # registry, with zero manual bindings.
        self.assertEqual(report["outcomes"],
                         [OUTCOME_VERIFIED_EXECUTED_OK])
        self.assertTrue(report["self_extension_verified"])
        self.assertEqual(
            report["cycle_reports"][0]["designed_bindings"],
            [f"helpers.{_HELPER_MODULE}:answer",
             f"helpers.{_HELPER_MODULE}:add_one"],
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
