"""Tests for cognitive_loop_designer_v1 — the loop designs its own cycles."""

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
    DESIGNER_ERROR_NO_VIABLE,
    DESIGNER_VERSION,
    CognitiveLoopDesignerV1,
    DesignerError,
    LoopDesign,
    PersistentDesignLedger,
    verify_design,
)
from omnia_dev_engine.cognitive.cognitive_selfloop_v1 import (
    CognitiveSelfLoopV1,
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
    """
).lstrip()

_HELPER_MODULE = "omnia_designer_support_alpha"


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


class DesignerSupport(unittest.TestCase):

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
        ])
        self.designer = CognitiveLoopDesignerV1(helpers_dir)
        self.ledger_dir = tempfile.mkdtemp(prefix="designer-ledger-")
        self.design_ledger_dir = tempfile.mkdtemp(
            prefix="designer-dledger-"
        )

    def tearDown(self):
        if self._sys_path_added:
            sys.path.remove(str(self._helpers_dir))
        self._tmp.cleanup()

    def _ledger(self, name="genesis.db"):
        return PersistentGenesisLedger(Path(self.ledger_dir) / name)

    def _dledger(self, name="design.db"):
        return PersistentDesignLedger(
            Path(self.design_ledger_dir) / name
        )

    def _seed_record(self, ledger, genesis_id, revision, caps,
                     outcome=OUTCOME_VERIFIED_EXECUTED_OK, error=""):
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
            outcome=outcome,
            error=error,
        )


class ConstructionTests(DesignerSupport):

    def test_version_tag(self):
        self.assertEqual(DESIGNER_VERSION, "cognitive_loop_designer_v1")

    def test_rejects_missing_repo_root(self):
        with self.assertRaises(DesignerError) as ctx:
            CognitiveLoopDesignerV1(self._helpers_dir / "no" / "such")
        self.assertIn("REPO_ROOT_MISSING", str(ctx.exception))


class DesignTests(DesignerSupport):

    def test_design_is_deterministic(self):
        ledger = self._ledger()
        d1 = self.designer.design(
            genesis_id="g", ledger=ledger, registry=self.registry,
        )
        d2 = self.designer.design(
            genesis_id="g", ledger=ledger, registry=self.registry,
        )
        self.assertEqual(d1.design_sha256, d2.design_sha256)
        self.assertEqual(d1.bindings, d2.bindings)
        self.assertEqual(d1.objective, d2.objective)
        self.assertTrue(verify_design(d1))
        ledger.close()

    def test_design_fields_are_pinned(self):
        ledger = self._ledger()
        design = self.designer.design(
            genesis_id="pinned", ledger=ledger, registry=self.registry,
        )
        self.assertIsInstance(design, LoopDesign)
        self.assertEqual(design.genesis_id, "pinned")
        self.assertEqual(
            [b["role"] for b in design.bindings],
            ["stage-1", "stage-2"],
        )
        self.assertEqual(
            design.registry_sha256, self.registry["registry_sha256"]
        )
        self.assertEqual(
            design.design_sha256,
            hashlib.sha256(_canonical(design.to_payload())).hexdigest(),
        )
        ledger.close()

    def test_tamper_detection_fail_closed(self):
        ledger = self._ledger()
        design = self.designer.design(
            genesis_id="tamper", ledger=ledger, registry=self.registry,
        )
        self.assertTrue(verify_design(design))
        object.__setattr__(design, "objective", "tampered-objective")
        self.assertFalse(verify_design(design))
        ledger.close()

    def test_design_sha_changes_when_ledger_changes(self):
        ledger = self._ledger()
        d1 = self.designer.design(
            genesis_id="g", ledger=ledger, registry=self.registry,
        )
        self._seed_record(
            ledger, "other-genesis", 0,
            [f"{_HELPER_MODULE}:zero_one"],
        )
        d2 = self.designer.design(
            genesis_id="g", ledger=ledger, registry=self.registry,
        )
        self.assertNotEqual(d1.design_sha256, d2.design_sha256)
        self.assertNotEqual(d1.ledger_sha256, d2.ledger_sha256)
        ledger.close()

    def test_exploration_prefers_untried_over_tried_good(self):
        ledger = self._ledger()
        # zero_one already tried-and-good; answer untried -> designer
        # must EXPLORE the untried zero-arg capability first.
        self._seed_record(
            ledger, "hist", 0, [f"{_HELPER_MODULE}:zero_one"],
        )
        design = self.designer.design(
            genesis_id="g", ledger=ledger, registry=self.registry,
        )
        self.assertEqual(
            design.bindings[0]["capability_id"],
            f"{_HELPER_MODULE}:answer",
        )
        self.assertIn("exploration", design.rationale)
        ledger.close()

    def test_exploit_prefers_known_good_fewest_uses(self):
        ledger = self._ledger()
        # Both zero-arg capabilities tried-and-good; add_one failed ->
        # excluded; zero_one used twice, answer once -> fewest uses wins.
        self._seed_record(
            ledger, "hist", 0, [f"{_HELPER_MODULE}:zero_one"],
        )
        self._seed_record(
            ledger, "hist", 1, [f"{_HELPER_MODULE}:zero_one"],
        )
        self._seed_record(
            ledger, "hist", 2, [f"{_HELPER_MODULE}:answer"],
        )
        self._seed_record(
            ledger, "bad", 0, [f"{_HELPER_MODULE}:add_one"],
            outcome=OUTCOME_VERIFIED_EXEC_FAILED, error="boom",
        )
        design = self.designer.design(
            genesis_id="g", ledger=ledger, registry=self.registry,
        )
        self.assertEqual(
            design.bindings[0]["capability_id"],
            f"{_HELPER_MODULE}:answer",
        )
        self.assertIn("exploit", design.rationale)
        ledger.close()

    def test_failed_capabilities_are_excluded(self):
        ledger = self._ledger()
        for cid in ("zero_one", "answer"):
            self._seed_record(
                ledger, "hist", len(ledger.list_records("hist")),
                [f"{_HELPER_MODULE}:{cid}"],
                outcome=OUTCOME_VERIFIED_EXEC_FAILED, error="f:" + cid,
            )
        with self.assertRaises(DesignerError) as ctx:
            self.designer.design(
                genesis_id="g", ledger=ledger, registry=self.registry,
            )
        self.assertIn(DESIGNER_ERROR_NO_VIABLE, str(ctx.exception))
        ledger.close()

    def test_missing_module_file_is_dropped(self):
        broken = _make_registry([
            ("no.such.module.path", "zero_one", "function"),
        ])
        with self.assertRaises(DesignerError) as ctx:
            self.designer.design(
                genesis_id="g", ledger=self._ledger(), registry=broken,
            )
        self.assertIn(DESIGNER_ERROR_NO_VIABLE, str(ctx.exception))

    def test_arity_analysis_is_real_ast(self):
        # add_one takes one positional arg -> never viable as stage-1,
        # viable as a chained stage-2.
        ledger = self._ledger()
        design = self.designer.design(
            genesis_id="g", ledger=ledger, registry=self.registry,
        )
        self.assertEqual(
            design.bindings[0]["capability_id"],
            f"{_HELPER_MODULE}:answer",  # alphabetically first zero-arg
        )
        self.assertEqual(
            design.bindings[1]["capability_id"],
            f"{_HELPER_MODULE}:add_one",
        )
        ledger.close()

    def test_explicit_candidate_pool(self):
        ledger = self._ledger()
        design = self.designer.design(
            genesis_id="g", ledger=ledger, registry=self.registry,
            candidate_pool=[f"{_HELPER_MODULE}:zero_one"],
            max_stages=1,
        )
        self.assertEqual(
            [b["capability_id"] for b in design.bindings],
            [f"{_HELPER_MODULE}:zero_one"],
        )
        self.assertEqual(len(design.bindings), 1)
        ledger.close()

    def test_unknown_candidate_rejected(self):
        with self.assertRaises(DesignerError) as ctx:
            self.designer.design(
                genesis_id="g", ledger=self._ledger(),
                registry=self.registry,
                candidate_pool=[f"{_HELPER_MODULE}:nope"],
            )
        self.assertIn("UNKNOWN_CANDIDATE", str(ctx.exception))

    def test_invalid_inputs_fail_closed(self):
        ledger = self._ledger()
        # genesis_id
        for bad in ("", None, 7):
            with self.assertRaises(DesignerError) as ctx:
                self.designer.design(
                    genesis_id=bad, ledger=ledger,
                    registry=self.registry,
                )
            self.assertIn("INVALID_GENESIS_ID", str(ctx.exception))
        # ledger
        for bad in (None, "ledger", 5):
            with self.assertRaises(DesignerError) as ctx:
                self.designer.design(
                    genesis_id="g", ledger=bad,
                    registry=self.registry,
                )
            self.assertIn("INVALID_LEDGER", str(ctx.exception))
        # registry
        for bad in (None, {}, {"capabilities": []}):
            with self.assertRaises(DesignerError) as ctx:
                self.designer.design(
                    genesis_id="g", ledger=ledger, registry=bad,
                )
            self.assertIn("INVALID_REGISTRY", str(ctx.exception))
        # max_stages
        for bad in (0, -1, "2", 1.5, True):
            with self.assertRaises(DesignerError) as ctx:
                self.designer.design(
                    genesis_id="g", ledger=ledger,
                    registry=self.registry, max_stages=bad,
                )
            self.assertIn("INVALID_MAX_STAGES", str(ctx.exception))
        # objective_prefix
        for bad in ("", None, 9):
            with self.assertRaises(DesignerError) as ctx:
                self.designer.design(
                    genesis_id="g", ledger=ledger,
                    registry=self.registry, objective_prefix=bad,
                )
            self.assertIn("INVALID_OBJECTIVE_PREFIX", str(ctx.exception))
        ledger.close()


class DesignLedgerTests(DesignerSupport):

    def test_roundtrip_and_set_outcome(self):
        ledger = self._ledger()
        design = self.designer.design(
            genesis_id="audit", ledger=ledger, registry=self.registry,
        )
        dledger = self._dledger()
        sha = dledger.record(design)
        self.assertEqual(sha, design.design_sha256)
        row = dledger.get(sha)
        self.assertIsNotNone(row)
        self.assertEqual(row["genesis_id"], "audit")
        self.assertEqual(row["bindings"],
                         [dict(b) for b in design.bindings])
        self.assertEqual(row["outcome"], "")
        self.assertTrue(
            dledger.set_outcome(sha, "DESIGN_APPLIED_OK")
        )
        row = dledger.get(sha)
        self.assertEqual(row["outcome"], "DESIGN_APPLIED_OK")
        self.assertEqual(
            dledger.list_designs("audit")[0]["design_sha256"], sha
        )
        self.assertEqual(dledger.list_designs("other"), [])
        self.assertIn("audit", [d["genesis_id"]
                                for d in dledger.list_designs()])
        dledger.close()
        ledger.close()

    def test_set_outcome_unknown_sha_returns_false(self):
        dledger = self._dledger()
        self.assertFalse(
            dledger.set_outcome("f" * 64, "DESIGN_APPLIED_OK")
        )
        dledger.close()

    def test_rejects_invalid_design_and_outcome(self):
        dledger = self._dledger()
        with self.assertRaises(DesignerError) as ctx:
            dledger.record(object())
        self.assertIn("INVALID_DESIGN", str(ctx.exception))
        ledger = self._ledger()
        design = self.designer.design(
            genesis_id="x", ledger=ledger, registry=self.registry,
        )
        with self.assertRaises(DesignerError) as ctx:
            dledger.set_outcome(design.design_sha256, "")
        self.assertIn("INVALID_OUTCOME", str(ctx.exception))
        with self.assertRaises(DesignerError) as ctx:
            dledger.set_outcome("", "DESIGN_APPLIED_OK")
        self.assertIn("INVALID_DESIGN_SHA", str(ctx.exception))
        dledger.close()
        ledger.close()


class WiredLoopTests(DesignerSupport):

    def test_design_to_bindings_feed_the_real_selfloop(self):
        ledger = self._ledger()
        dledger = self._dledger()
        design = self.designer.design(
            genesis_id="wired", ledger=ledger, registry=self.registry,
        )
        bindings = design.to_bindings()
        self.assertEqual(len(bindings), 2)
        self.assertEqual(bindings[0].capability_id,
                         f"{_HELPER_MODULE}:answer")
        workspace = Path(tempfile.mkdtemp(prefix="designer-ws-")) / "ws"
        workspace.mkdir()
        report = CognitiveSelfLoopV1().run(
            genesis_id=design.genesis_id,
            objective=design.objective,
            bindings=bindings,
            ledger=ledger,
            workspace_root=str(workspace),
            allowed_root=str(workspace.parent),
            cycles=1,
            registry=self.registry,
        )
        self.assertEqual(report["outcomes"],
                         [OUTCOME_VERIFIED_EXECUTED_OK])
        self.assertTrue(report["self_extension_verified"])
        sha = dledger.record(design)
        self.assertTrue(
            dledger.set_outcome(sha, "DESIGN_APPLIED_OK")
        )
        # The next design sees the changed ledger -> different design.
        design2 = self.designer.design(
            genesis_id="wired", ledger=ledger, registry=self.registry,
        )
        self.assertNotEqual(
            design.design_sha256, design2.design_sha256
        )
        self.assertNotEqual(
            [b["capability_id"] for b in design.bindings],
            [b["capability_id"] for b in design2.bindings],
        )
        dledger.close()
        ledger.close()

    def test_real_discovery_registry_end_to_end(self):
        repo = Path(tempfile.mkdtemp(prefix="designer-repo-"))
        pkg = repo / "helpers"
        pkg.mkdir()
        (pkg / f"{_HELPER_MODULE}.py").write_text(
            _HELPER_ALPHA, encoding="utf-8")
        sys.path.insert(0, str(repo))
        self.addCleanup(sys.path.remove, str(repo))
        reg = CapabilityDiscoveryV1(
            str(repo), packages=("helpers",)).discover()
        designer = CognitiveLoopDesignerV1(repo)
        ledger = self._ledger("real.db")
        design = designer.design(
            genesis_id="real", ledger=ledger, registry=reg,
        )
        caps = [b["capability_id"] for b in design.bindings]
        self.assertEqual(caps[0], f"helpers.{_HELPER_MODULE}:answer")
        self.assertEqual(caps[1], f"helpers.{_HELPER_MODULE}:add_one")
        bindings = design.to_bindings()
        workspace = Path(tempfile.mkdtemp(prefix="designer-ws2-")) / "ws"
        workspace.mkdir()
        report = CognitiveSelfLoopV1().run(
            genesis_id=design.genesis_id,
            objective=design.objective,
            bindings=bindings,
            ledger=ledger,
            workspace_root=str(workspace),
            allowed_root=str(workspace.parent),
            cycles=1,
            registry=reg,
        )
        self.assertEqual(report["outcomes"],
                         [OUTCOME_VERIFIED_EXECUTED_OK])
        ledger.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
