# OMNIA queue step 066 (2026-12-31): COGNITIVE STEP — §6 Architecture
# Synthesis closing the §7 loop. The v3_4 generation engine is connected to
# the cognitive stack: §7 genesis artifacts are materialized as REAL modules
# through the v3_4 isolated build pipeline (path-boundary enforced, sha-
# pinned, append-only BuildRegistry, verified=False lock), then §5 discovery
# REDISCOVERS them as new capabilities, then they are EVALUATED by actually
# running their entrypoint. discover -> genesis -> synthesize -> rediscover
# -> evaluate -> record -> revise: OMNIA building, seeing, and running its
# own new capability.
import hashlib
import json
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

from omnia_dev_engine.cognitive.capability_composition_v1 import (
    CapabilityCompositionV1,
    CompositionBinding,
)
from omnia_dev_engine.cognitive.capability_discovery_v1 import CapabilityDiscoveryV1
from omnia_dev_engine.cognitive.cognitive_genesis_v1 import (
    CognitiveGenesisV1,
    PersistentGenesisLedger,
)
from omnia_dev_engine.cognitive.architecture_synthesis_v1 import (
    OUTCOME_SYNTHESIZED_OK,
    ArchitectureSynthesisV1,
    SynthesisError,
    sanitize_module_name,
)
from omnia_dev_engine.v3_4_generated.build_registry import BuildRegistry

_HELPER_ALPHA = textwrap.dedent(
    """
    def zero_one():
        return 1

    def add_one(x):
        return x + 1
    """
).lstrip()

_HELPER_MODULE = "omnia_synthesis_support_alpha"


def _canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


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


class SynthesisSupport(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        helper_dir = Path(self._tmp.name) / "helpers"
        helper_dir.mkdir()
        (helper_dir / f"{_HELPER_MODULE}.py").write_text(_HELPER_ALPHA, encoding="utf-8")
        self._sys_path_added = str(helper_dir) not in sys.path
        if self._sys_path_added:
            sys.path.insert(0, str(helper_dir))

        self.registry = _make_registry([
            (_HELPER_MODULE, "zero_one", "function"),
            (_HELPER_MODULE, "add_one", "function"),
        ])
        from omnia_dev_engine.cognitive.capability_composition_v1 import (
            CapabilityCompositionV1 as _Comp,
        )
        self.genesis = CognitiveGenesisV1(_Comp(self.registry))
        self.synthesis = ArchitectureSynthesisV1(self.genesis)

        root_tmp = tempfile.mkdtemp(prefix="synthesis-root-")
        self.allowed_root = root_tmp
        self.workspace = str(Path(root_tmp) / "ws")
        Path(self.workspace).mkdir()
        self._root_tmp = root_tmp

    def tearDown(self):
        if self._sys_path_added:
            sys.path.remove(str(Path(self._tmp.name) / "helpers"))
        self._tmp.cleanup()

    def _bindings(self, names=("zero_one", "add_one")):
        return [CompositionBinding(capability_id=f"{_HELPER_MODULE}:{n}", role=f"stage-{i}")
                for i, n in enumerate(names, start=1)]

    def _genesis_artifact(self, genesis_id="synth-demo", revision=0, names=("zero_one", "add_one")):
        manifest = self.genesis.plan(
            genesis_id=genesis_id, revision=revision, objective="synthesis demo",
            bindings=self._bindings(names),
        )
        generated = self.genesis.generate(manifest)
        return manifest, generated


class SynthesizeTests(SynthesisSupport):

    def test_rejects_invalid_genesis_engine(self):
        with self.assertRaises(SynthesisError) as ctx:
            ArchitectureSynthesisV1(object())
        self.assertIn("INVALID_GENESIS_ENGINE", str(ctx.exception))

    def test_synthesize_happy_path(self):
        manifest, generated = self._genesis_artifact()
        result = self.synthesis.synthesize(
            manifest=manifest, generated=generated,
            workspace_root=self.workspace, allowed_root=self.allowed_root,
        )
        module_path = Path(result["module_path"])
        self.assertTrue(module_path.is_file())
        self.assertEqual(
            hashlib.sha256(module_path.read_bytes()).hexdigest(),
            result["module_sha256"],
        )
        self.assertEqual(len(result["synthesis_sha256"]), 64)
        self.assertFalse(result["cached"])
        # v3_4 BuildRegistry recorded the synthesis with hash integrity PASS
        reg = BuildRegistry(registry_path=result["registry_path"],
                            allowed_root=self.allowed_root)
        records = reg.list_records(build_id=result["build_id"])
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["hash_integrity"], "PASS")
        self.assertIs(records[0]["verified"], False)

    def test_synthesize_creates_package_init(self):
        manifest, generated = self._genesis_artifact()
        result = self.synthesis.synthesize(
            manifest=manifest, generated=generated,
            workspace_root=self.workspace, allowed_root=self.allowed_root,
        )
        init = Path(result["module_path"]).parent / "__init__.py"
        self.assertTrue(init.is_file())

    def test_synthesize_rejects_unverified_genesis_artifact(self):
        manifest, generated = self._genesis_artifact()
        tampered = dict(generated, source=generated["source"] + "\n# tamper\n")
        with self.assertRaises(SynthesisError) as ctx:
            self.synthesis.synthesize(
                manifest=manifest, generated=tampered,
                workspace_root=self.workspace, allowed_root=self.allowed_root,
            )
        self.assertIn("GENESIS_VERIFY_FAILED", str(ctx.exception))

    def test_synthesize_idempotent_no_duplicate_records(self):
        manifest, generated = self._genesis_artifact()
        first = self.synthesis.synthesize(
            manifest=manifest, generated=generated,
            workspace_root=self.workspace, allowed_root=self.allowed_root,
        )
        second = self.synthesis.synthesize(
            manifest=manifest, generated=generated,
            workspace_root=self.workspace, allowed_root=self.allowed_root,
        )
        self.assertTrue(second["cached"])
        self.assertEqual(first["synthesis_sha256"], second["synthesis_sha256"])
        reg = BuildRegistry(registry_path=first["registry_path"],
                            allowed_root=self.allowed_root)
        self.assertEqual(len(reg.list_records()), 1)

    def test_synthesize_sha_conflict_is_hard_error(self):
        manifest, generated = self._genesis_artifact()
        self.synthesis.synthesize(
            manifest=manifest, generated=generated,
            workspace_root=self.workspace, allowed_root=self.allowed_root,
        )
        Path(self.workspace, "generated").mkdir(exist_ok=True)
        module_name = sanitize_module_name(manifest.genesis_id, manifest.revision)
        target = Path(self.workspace, "generated", f"{module_name}.py")
        target.write_text("# tampered content\n", encoding="utf-8")
        with self.assertRaises(SynthesisError) as ctx:
            self.synthesis.synthesize(
                manifest=manifest, generated=generated,
                workspace_root=self.workspace, allowed_root=self.allowed_root,
            )
        self.assertIn("MODULE_SHA_CONFLICT", str(ctx.exception))

    def test_synthesize_enforces_path_boundary(self):
        manifest, generated = self._genesis_artifact()
        with self.assertRaises(PermissionError):
            self.synthesis.synthesize(
                manifest=manifest, generated=generated,
                workspace_root="/definitely/outside/workspace",
                allowed_root=self.allowed_root,
            )

    def test_synthesis_sha_is_workspace_independent(self):
        manifest, generated = self._genesis_artifact()
        ws_a = Path(self.allowed_root) / "ws-a"
        ws_b = Path(self.allowed_root) / "ws-b"
        ws_a.mkdir(); ws_b.mkdir()
        ra = self.synthesis.synthesize(
            manifest=manifest, generated=generated,
            workspace_root=ws_a, allowed_root=self.allowed_root,
        )
        rb = self.synthesis.synthesize(
            manifest=manifest, generated=generated,
            workspace_root=ws_b, allowed_root=self.allowed_root,
        )
        self.assertEqual(ra["synthesis_sha256"], rb["synthesis_sha256"])

    def test_module_name_sanitized(self):
        self.assertEqual(
            sanitize_module_name("Synth Demo 1", 3), "genesis_synth_demo_1_r3"
        )
        self.assertEqual(
            sanitize_module_name("__weird--id!", 0), "genesis_weird_id_r0"
        )


class RediscoverTests(SynthesisSupport):
    """The self-extension moment: §5 sees what OMNIA just built."""

    def test_rediscover_finds_new_capability(self):
        manifest, generated = self._genesis_artifact()
        result = self.synthesis.synthesize(
            manifest=manifest, generated=generated,
            workspace_root=self.workspace, allowed_root=self.allowed_root,
        )
        new_registry = self.synthesis.rediscover(self.workspace)
        ids = [c["capability_id"] for c in new_registry["capabilities"]]
        expected = f"generated.{result['module_name']}:run_genesis_pipeline"
        self.assertIn(expected, ids)
        self.assertEqual(new_registry["modules_scanned"], 2)  # __init__ + module

    def test_new_registry_is_a_new_revision_of_the_world(self):
        manifest, generated = self._genesis_artifact()
        self.synthesis.synthesize(
            manifest=manifest, generated=generated,
            workspace_root=self.workspace, allowed_root=self.allowed_root,
        )
        new_registry = self.synthesis.rediscover(self.workspace)
        self.assertNotEqual(new_registry["registry_sha256"], self.registry["registry_sha256"])

    def test_rediscover_rejects_unsynthesized_workspace(self):
        empty = tempfile.mkdtemp(prefix="empty-ws-")
        with self.assertRaises(SynthesisError) as ctx:
            self.synthesis.rediscover(empty)
        self.assertIn("WORKSPACE_NOT_SYNTHESIZED", str(ctx.exception))

    def test_composition_engine_over_new_registry(self):
        manifest, generated = self._genesis_artifact()
        self.synthesis.synthesize(
            manifest=manifest, generated=generated,
            workspace_root=self.workspace, allowed_root=self.allowed_root,
        )
        comp = self.synthesis.compose_from_workspace(self.workspace)
        module_name = sanitize_module_name(manifest.genesis_id, manifest.revision)
        # The composition engine resolves via importlib; expose the isolated
        # workspace on sys.path only for this resolution, then restore.
        sys.path.insert(0, str(self.workspace))
        self.addCleanup(sys.path.remove, str(self.workspace))
        info = comp.resolve(f"generated.{module_name}:run_genesis_pipeline")
        self.assertTrue(info["is_callable"])
        self.assertTrue(info["callable_with_no_args"])  # entrypoint(initial=None)


class EvaluateTests(SynthesisSupport):

    def test_evaluate_actually_runs_the_new_capability(self):
        manifest, generated = self._genesis_artifact()
        result = self.synthesis.synthesize(
            manifest=manifest, generated=generated,
            workspace_root=self.workspace, allowed_root=self.allowed_root,
        )
        evaluation = self.synthesis.evaluate(result["module_path"])
        self.assertTrue(evaluation["loaded"])
        self.assertTrue(evaluation["executed"], evaluation)
        self.assertIsNone(evaluation["error"])
        # value is repr() of the real pipeline result dict: {'value': 2, 'trace': [...]}.
        self.assertIn("'value': 2", evaluation["value"])  # zero_one() -> 1, add_one(1) -> 2

    def test_evaluate_reports_missing_entrypoint_as_data(self):
        fake = Path(self.workspace) / "not_a_capability.py"
        fake.write_text("X = 1\n", encoding="utf-8")
        evaluation = self.synthesis.evaluate(fake)
        self.assertTrue(evaluation["loaded"])
        self.assertFalse(evaluation["executed"])
        self.assertEqual(evaluation["error"], "ENTRYPOINT_MISSING")

    def test_evaluate_missing_file_raises(self):
        with self.assertRaises(SynthesisError) as ctx:
            self.synthesis.evaluate("/no/such/module_xyz.py")
        self.assertIn("MODULE_FILE_MISSING", str(ctx.exception))


class FullLoopTests(SynthesisSupport):
    """discover -> genesis -> synthesize -> rediscover -> evaluate -> record."""

    def test_full_self_extension_cycle_recorded_in_ledger(self):
        ledger = PersistentGenesisLedger(Path(self.workspace) / "genesis_ledger.db")
        try:
            manifest, generated = self._genesis_artifact(genesis_id="self-extend")
            # 1. genesis cycle
            self.assertTrue(self.genesis.verify(manifest, generated)["verified"])
            execution = self.genesis.execute(manifest, generated)
            self.assertTrue(execution["executed"])
            # 2. synthesize through v3_4
            synthesis = self.synthesis.synthesize(
                manifest=manifest, generated=generated,
                workspace_root=self.workspace, allowed_root=self.allowed_root,
            )
            # 3. rediscover: the new capability exists
            new_registry = self.synthesis.rediscover(self.workspace)
            module_name = sanitize_module_name("self-extend", 0)
            self.assertIn(
                f"generated.{module_name}:run_genesis_pipeline",
                [c["capability_id"] for c in new_registry["capabilities"]],
            )
            # 4. evaluate: it actually runs
            evaluation = self.synthesis.evaluate(synthesis["module_path"])
            self.assertTrue(evaluation["executed"])
            # 5. record + ledger-driven revision
            ledger.record(
                manifest=manifest,
                generated_sha256=synthesis["module_sha256"],
                outcome=OUTCOME_SYNTHESIZED_OK,
            )
            self.assertEqual(ledger.next_revision("self-extend"), 1)
            latest = ledger.latest("self-extend")
            self.assertEqual(latest["outcome"], OUTCOME_SYNTHESIZED_OK)
        finally:
            ledger.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
