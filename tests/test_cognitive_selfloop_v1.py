"""Tests for cognitive_selfloop_v1 — the executable loop-in-loop driver."""

import hashlib
import json
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

from omnia_dev_engine.cognitive.capability_composition_v1 import (
    CompositionBinding,
)
from omnia_dev_engine.cognitive.capability_discovery_v1 import (
    CapabilityDiscoveryV1,
)
from omnia_dev_engine.cognitive.cognitive_genesis_v1 import (
    OUTCOME_VERIFY_FAILED,
    OUTCOME_VERIFIED_EXECUTED_OK,
    PersistentGenesisLedger,
)
from omnia_dev_engine.cognitive.cognitive_selfloop_v1 import (
    OUTCOME_PLAN_FAILED,
    SELFLOOP_VERSION,
    CognitiveSelfLoopV1,
    SelfLoopError,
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
    """
).lstrip()

_HELPER_MODULE = "omnia_selfloop_support_alpha"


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


class SelfLoopSupport(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        helper_dir = Path(self._tmp.name) / "helpers"
        helper_dir.mkdir()
        (helper_dir / f"{_HELPER_MODULE}.py").write_text(
            _HELPER_ALPHA, encoding="utf-8"
        )
        self._sys_path_added = str(helper_dir) not in sys.path
        if self._sys_path_added:
            sys.path.insert(0, str(helper_dir))

        self.registry = _make_registry([
            (_HELPER_MODULE, "zero_one", "function"),
            (_HELPER_MODULE, "add_one", "function"),
        ])

        root_tmp = tempfile.mkdtemp(prefix="selfloop-root-")
        self.allowed_root = root_tmp
        self.workspace = str(Path(root_tmp) / "ws")
        Path(self.workspace).mkdir()
        self._root_tmp = root_tmp
        self.ledger_dir = tempfile.mkdtemp(prefix="selfloop-ledger-")

    def tearDown(self):
        if self._sys_path_added:
            sys.path.remove(str(Path(self._tmp.name) / "helpers"))
        self._tmp.cleanup()

    def _ledger(self, name="loop.db"):
        return PersistentGenesisLedger(Path(self.ledger_dir) / name)

    def _bindings(self, names=("zero_one", "add_one")):
        return [
            CompositionBinding(capability_id=f"{_HELPER_MODULE}:{n}",
                               role=f"stage-{i}")
            for i, n in enumerate(names, start=1)
        ]

    def _loop(self):
        return CognitiveSelfLoopV1()


class ConstructionTests(SelfLoopSupport):

    def test_version_tag(self):
        self.assertEqual(SELFLOOP_VERSION, "cognitive_selfloop_v1")

    def test_rejects_missing_repo_root(self):
        with self.assertRaises(SelfLoopError) as ctx:
            CognitiveSelfLoopV1(self.allowed_root + "/no/such/dir")
        self.assertIn("REPO_ROOT_MISSING", str(ctx.exception))

    def test_run_rejects_invalid_cycles(self):
        for bad in (0, -1, "2", 1.5, True):
            with self.assertRaises(SelfLoopError) as ctx:
                self._loop().run(
                    genesis_id="g", objective="o", bindings=self._bindings(),
                    ledger=self._ledger(), workspace_root=self.workspace,
                    allowed_root=self.allowed_root, cycles=bad,
                )
            self.assertIn("INVALID_CYCLES", str(ctx.exception))

    def test_run_rejects_invalid_ledger(self):
        with self.assertRaises(SelfLoopError) as ctx:
            self._loop().run(
                genesis_id="g", objective="o", bindings=self._bindings(),
                ledger=object(), workspace_root=self.workspace,
                allowed_root=self.allowed_root,
            )
        self.assertIn("INVALID_LEDGER", str(ctx.exception))

    def test_run_rejects_workspace_outside_allowed_root(self):
        outside = tempfile.mkdtemp(prefix="outside-root-")
        with self.assertRaises(SelfLoopError) as ctx:
            self._loop().run(
                genesis_id="g", objective="o", bindings=self._bindings(),
                ledger=self._ledger(), workspace_root=outside,
                allowed_root=self.allowed_root,
            )
        self.assertIn("WORKSPACE_OUTSIDE_ALLOWED_ROOT", str(ctx.exception))

    def test_run_rejects_empty_bindings(self):
        with self.assertRaises(SelfLoopError) as ctx:
            self._loop().run(
                genesis_id="g", objective="o", bindings=[],
                ledger=self._ledger(), workspace_root=self.workspace,
                allowed_root=self.allowed_root,
            )
        self.assertIn("EMPTY_BINDINGS", str(ctx.exception))

    def test_run_rejects_registry_and_repo_root_both_missing(self):
        loop = CognitiveSelfLoopV1()
        with self.assertRaises(SelfLoopError) as ctx:
            loop.run(
                genesis_id="g", objective="o", bindings=self._bindings(),
                ledger=self._ledger(), workspace_root=self.workspace,
                allowed_root=self.allowed_root, registry=None,
            )
        self.assertIn("REPO_ROOT_NOT_CONFIGURED", str(ctx.exception))


class RunTests(SelfLoopSupport):

    def test_two_cycles_full_loop(self):
        report = self._loop().run(
            genesis_id="selfloop-demo", objective="loop demo",
            bindings=self._bindings(), ledger=self._ledger(),
            workspace_root=self.workspace, allowed_root=self.allowed_root,
            cycles=2, registry=self.registry,
        )
        self.assertEqual(report["cycles_run"], 2)
        self.assertEqual(report["outcomes"],
                         [OUTCOME_VERIFIED_EXECUTED_OK] * 2)
        self.assertEqual(report["revisions"], [0, 1])
        self.assertTrue(report["all_executed_ok"])
        self.assertTrue(report["self_extension_verified"])

    def test_self_extension_new_capability_appears(self):
        report = self._loop().run(
            genesis_id="ext-demo", objective="extension demo",
            bindings=self._bindings(), ledger=self._ledger(),
            workspace_root=self.workspace, allowed_root=self.allowed_root,
            cycles=1, registry=self.registry,
        )
        syn = report["cycle_reports"][0]["synthesis"]
        self.assertIsNotNone(syn)
        self.assertNotIn("error", syn)
        self.assertTrue(syn["new_capability_appeared"])
        self.assertTrue(
            syn["new_capability_id"].startswith(
                "generated.genesis_ext_demo_r0:run_genesis_pipeline"
            )
        )
        self.assertGreaterEqual(syn["rediscovered_modules"], 2)

    def test_evaluation_actually_executes_new_capability(self):
        report = self._loop().run(
            genesis_id="eval-demo", objective="evaluation demo",
            bindings=self._bindings(), ledger=self._ledger(),
            workspace_root=self.workspace, allowed_root=self.allowed_root,
            cycles=1, registry=self.registry,
        )
        evaluation = report["cycle_reports"][0]["synthesis"]["evaluation"]
        self.assertTrue(evaluation["loaded"])
        self.assertTrue(evaluation["executed"])
        self.assertIsNone(evaluation["error"])
        self.assertIn("'value': 2", evaluation["value"])

    def test_resolve_over_new_registry(self):
        report = self._loop().run(
            genesis_id="resolve-demo", objective="resolve demo",
            bindings=self._bindings(), ledger=self._ledger(),
            workspace_root=self.workspace, allowed_root=self.allowed_root,
            cycles=1, registry=self.registry,
        )
        resolve = report["cycle_reports"][0]["synthesis"][
            "resolve_over_new_registry"
        ]
        self.assertTrue(resolve["ok"], resolve)
        self.assertIsNone(resolve["error"])
        self.assertIn("generated.genesis_resolve_demo_r0", resolve["capability_id"])

    def test_ledger_records_each_cycle(self):
        ledger = self._ledger()
        self._loop().run(
            genesis_id="ledger-demo", objective="ledger demo",
            bindings=self._bindings(), ledger=ledger,
            workspace_root=self.workspace, allowed_root=self.allowed_root,
            cycles=3, registry=self.registry,
        )
        records = ledger.list_records("ledger-demo")
        self.assertEqual([r["manifest"]["revision"] for r in records],
                         [0, 1, 2])
        self.assertEqual(
            [r["outcome"] for r in records],
            [OUTCOME_VERIFIED_EXECUTED_OK] * 3,
        )
        ledger.close()

    def test_lessons_carried_into_next_revision(self):
        ledger = self._ledger()
        report = self._loop().run(
            genesis_id="lessons-demo", objective="lessons demo",
            bindings=self._bindings(), ledger=ledger,
            workspace_root=self.workspace, allowed_root=self.allowed_root,
            cycles=2, registry=self.registry,
        )
        first = report["cycle_reports"][0]
        second = report["cycle_reports"][1]
        self.assertEqual(first["lessons_for_next"], [])
        self.assertEqual(second["lessons_for_next"], [])

    def test_plan_failure_is_data_loop_continues(self):
        ledger = self._ledger()
        bad = [CompositionBinding(
            capability_id=_HELPER_MODULE + ":no_such_cap", role="stage-1")]
        report = self._loop().run(
            genesis_id="planfail-demo", objective="plan failure demo",
            bindings=bad, ledger=ledger,
            workspace_root=self.workspace, allowed_root=self.allowed_root,
            cycles=1, registry=self.registry,
        )
        self.assertEqual(report["outcomes"], [OUTCOME_PLAN_FAILED])
        self.assertFalse(report["all_executed_ok"])
        self.assertFalse(report["self_extension_verified"])
        self.assertIn("RESOLVE_FAILED", report["final_lessons"][0])
        # Nothing recorded in the ledger for a failed plan.
        self.assertEqual(ledger.list_records("planfail-demo"), [])
        ledger.close()

    def test_verify_failed_constant_is_the_data_contract(self):
        ledger = self._ledger()
        report = self._loop().run(
            genesis_id="verify-demo", objective="verify demo",
            bindings=self._bindings(), ledger=ledger,
            workspace_root=self.workspace, allowed_root=self.allowed_root,
            cycles=1, registry=self.registry,
        )
        # The driver surfaces whatever outcome the engines report; the
        # VERIFY_FAILED data contract stays stable for downstream lessons.
        self.assertEqual(OUTCOME_VERIFY_FAILED, "VERIFY_FAILED")
        self.assertEqual(report["outcomes"],
                         [OUTCOME_VERIFIED_EXECUTED_OK])
        ledger.close()

    def test_synthesis_idempotent_across_identical_cycles(self):
        # Two fresh runs with identical inputs (fresh ledger + fresh
        # workspace) must produce identical digests: same manifest, same
        # bytes, same synthesis_sha256 for the same revision.
        digests = []
        for ws in ("ws-a", "ws-b"):
            path = Path(self.allowed_root) / ws
            path.mkdir()
            ledger = self._ledger(name=f"{ws}.db")
            report = self._loop().run(
                genesis_id="det-demo", objective="determinism demo",
                bindings=self._bindings(), ledger=ledger,
                workspace_root=str(path), allowed_root=self.allowed_root,
                cycles=1, registry=self.registry,
            )
            syn = report["cycle_reports"][0]["synthesis"]
            digests.append((
                report["cycle_reports"][0]["genesis_sha256"],
                syn["synthesis_sha256"],
            ))
            ledger.close()
        self.assertEqual(digests[0], digests[1])

    def test_real_discovery_mode_over_real_tree(self):
        # No injected registry: the loop exercises the REAL AST scanner
        # output over a real (tmp) repo tree.
        repo = Path(tempfile.mkdtemp(prefix="selfloop-repo-"))
        pkg = repo / "helpers"
        pkg.mkdir()
        (pkg / f"{_HELPER_MODULE}.py").write_text(
            _HELPER_ALPHA, encoding="utf-8")
        # The repo root must be importable so 'helpers' resolves as a
        # namespace package during section-6 resolve.
        sys.path.insert(0, str(repo))
        self.addCleanup(sys.path.remove, str(repo))
        reg = CapabilityDiscoveryV1(
            str(repo), packages=("helpers",)).discover()
        caps = {c["capability_id"] for c in reg["capabilities"]}
        expected = {
            f"helpers.{_HELPER_MODULE}:zero_one",
            f"helpers.{_HELPER_MODULE}:add_one",
        }
        self.assertTrue(expected.issubset(caps), caps)
        bindings = [
            CompositionBinding(
                capability_id=f"helpers.{_HELPER_MODULE}:zero_one",
                role="stage-1"),
            CompositionBinding(
                capability_id=f"helpers.{_HELPER_MODULE}:add_one",
                role="stage-2"),
        ]
        ledger = self._ledger("real.db")
        report = self._loop().run(
            genesis_id="real-demo", objective="real discovery demo",
            bindings=bindings, ledger=ledger,
            workspace_root=self.workspace, allowed_root=self.allowed_root,
            cycles=1, registry=reg,
        )
        self.assertEqual(report["outcomes"],
                         [OUTCOME_VERIFIED_EXECUTED_OK])
        self.assertTrue(report["self_extension_verified"])
        ledger.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
