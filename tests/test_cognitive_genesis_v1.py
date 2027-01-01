# OMNIA queue step 065 (2026-12-31): COGNITIVE STEP — §7 Cognitive Genesis.
# Real genesis loop over the §5 registry + §6 composition substrate:
# manifest (plan) -> generate (deterministic code synthesis) -> verify
# (fail-closed) -> execute (actually runs the synthesized pipeline) ->
# record (persistent ledger) -> revise (ledger-driven revision + lessons).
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
    ENTRYPOINT_NAME,
    CognitiveGenesisV1,
    GenesisError,
    GenesisManifest,
    OUTCOME_VERIFY_FAILED,
    OUTCOME_VERIFIED_EXEC_FAILED,
    OUTCOME_VERIFIED_EXECUTED_OK,
    PersistentGenesisLedger,
)

REPO_ROOT = Path(__file__).resolve().parents[1]

# Pure, zero-arg/one-arg helper module injected on sys.path for the
# execution tests. Lives in a temp dir; never touches the repo.
_HELPER_ALPHA = textwrap.dedent(
    """
    def zero_one():
        return 1

    def add_one(x):
        return x + 1
    """
).lstrip()

_HELPER_MODULE = "omnia_genesis_support_alpha"


def _canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def _make_registry(entries):
    """Handcrafted §5-shaped registry over synthetic importable modules."""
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


class GenesisSupport(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        tmp_path = Path(self._tmp.name)
        (tmp_path / f"{_HELPER_MODULE}.py").write_text(_HELPER_ALPHA, encoding="utf-8")
        self._sys_path_added = str(tmp_path) not in sys.path
        if self._sys_path_added:
            sys.path.insert(0, str(tmp_path))
        self.registry = _make_registry([
            (_HELPER_MODULE, "zero_one", "function"),
            (_HELPER_MODULE, "add_one", "function"),
            ("omnia_dev_engine.cognitive.capability_discovery_v1",
             "CapabilityDiscoveryV1", "class"),
        ])
        self.comp = CapabilityCompositionV1(self.registry)
        self.genesis = CognitiveGenesisV1(self.comp)
        self.ledger_dir = tempfile.mkdtemp(prefix="genesis-ledger-")

    def tearDown(self):
        if self._sys_path_added:
            sys.path.remove(str(self._tmp.name))
        self._tmp.cleanup()

    def _bindings(self, names):
        return [CompositionBinding(capability_id=f"{_HELPER_MODULE}:{n}", role=f"stage-{i}")
                for i, n in enumerate(names, start=1)]

    def _manifest(self, names=("zero_one", "add_one"), revision=0, lessons=()):
        return self.genesis.plan(
            genesis_id="genesis-test", revision=revision, objective="test chain",
            bindings=self._bindings(list(names)), lessons=lessons,
        )


class GenesisManifestTests(GenesisSupport):

    def test_manifest_is_frozen(self):
        manifest = self._manifest()
        with self.assertRaises(Exception):
            manifest.revision = 5  # type: ignore[misc]

    def test_genesis_sha_deterministic(self):
        a = self._manifest()
        b = self._manifest()
        self.assertEqual(a.genesis_sha256, b.genesis_sha256)
        self.assertEqual(len(a.genesis_sha256), 64)

    def test_genesis_sha_changes_with_lessons(self):
        a = self._manifest(lessons=())
        b = self._manifest(lessons=("prior error",))
        self.assertNotEqual(a.genesis_sha256, b.genesis_sha256)

    def test_to_dict_roundtrip(self):
        manifest = self._manifest()
        d = manifest.to_dict()
        self.assertEqual(d["genesis_id"], "genesis-test")
        self.assertEqual(d["revision"], 0)
        self.assertEqual([s["qualname"] for s in d["stages"]], ["zero_one", "add_one"])


class GenesisPlanTests(GenesisSupport):

    def test_rejects_empty_genesis_id(self):
        with self.assertRaises(GenesisError) as ctx:
            self.genesis.plan(genesis_id="", revision=0, objective="x",
                              bindings=self._bindings(["zero_one"]))
        self.assertIn("INVALID_GENESIS_ID", str(ctx.exception))

    def test_rejects_negative_revision(self):
        with self.assertRaises(GenesisError) as ctx:
            self.genesis.plan(genesis_id="g", revision=-1, objective="x",
                              bindings=self._bindings(["zero_one"]))
        self.assertIn("INVALID_REVISION", str(ctx.exception))

    def test_rejects_empty_bindings(self):
        with self.assertRaises(GenesisError) as ctx:
            self.genesis.plan(genesis_id="g", revision=0, objective="x", bindings=[])
        self.assertIn("EMPTY_BINDINGS", str(ctx.exception))

    def test_rejects_duplicate_bindings(self):
        with self.assertRaises(GenesisError) as ctx:
            self.genesis.plan(genesis_id="g", revision=0, objective="x",
                              bindings=self._bindings(["zero_one", "zero_one"]))
        self.assertIn("DUPLICATE_CAPABILITY_BINDING", str(ctx.exception))

    def test_rejects_unknown_capability(self):
        bad = [CompositionBinding(capability_id="no.such.module:Nope", role="stage-1")]
        with self.assertRaises(GenesisError) as ctx:
            self.genesis.plan(genesis_id="g", revision=0, objective="x", bindings=bad)
        self.assertIn("RESOLVE_FAILED", str(ctx.exception))
        self.assertIn("CAPABILITY_NOT_IN_REGISTRY", str(ctx.exception))

    def test_plan_pins_registry_revision(self):
        manifest = self._manifest()
        self.assertEqual(manifest.registry_sha256, self.registry["registry_sha256"])


class GenesisGenerateTests(GenesisSupport):

    def test_generate_is_deterministic(self):
        manifest = self._manifest()
        a = self.genesis.generate(manifest)
        b = self.genesis.generate(manifest)
        self.assertEqual(a["source"], b["source"])
        self.assertEqual(a["generated_sha256"], b["generated_sha256"])
        self.assertEqual(len(a["generated_sha256"]), 64)

    def test_generated_source_carries_manifest_constants(self):
        manifest = self._manifest(revision=3)
        source = self.genesis.generate(manifest)["source"]
        self.assertIn("GENESIS_ID = 'genesis-test'", source)
        self.assertIn("REVISION = 3", source)
        self.assertIn(ENTRYPOINT_NAME, source)
        self.assertIn("zero_one", source)

    def test_generate_rejects_foreign_registry_revision(self):
        manifest = self._manifest()
        doctored = GenesisManifest(
            genesis_id=manifest.genesis_id,
            revision=manifest.revision,
            objective=manifest.objective,
            registry_sha256="f" * 64,
            stages=manifest.stages,
            lessons=manifest.lessons,
        )
        with self.assertRaises(GenesisError) as ctx:
            self.genesis.generate(doctored)
        self.assertIn("GENESIS_REGISTRY_REVISION_MISMATCH", str(ctx.exception))

    def test_generate_rejects_non_manifest(self):
        with self.assertRaises(GenesisError):
            self.genesis.generate({"genesis_id": "not-a-manifest"})


class GenesisVerifyTests(GenesisSupport):

    def test_verify_happy_path(self):
        manifest = self._manifest()
        generated = self.genesis.generate(manifest)
        verdict = self.genesis.verify(manifest, generated)
        self.assertTrue(verdict["verified"])
        self.assertEqual(verdict["failures"], [])

    def test_verify_catches_tampered_source(self):
        manifest = self._manifest()
        generated = self.genesis.generate(manifest)
        tampered = dict(generated, source=generated["source"] + "\n# tampered\n")
        verdict = self.genesis.verify(manifest, tampered)
        self.assertFalse(verdict["verified"])
        self.assertIn("GENERATED_SHA_MISMATCH", verdict["failures"])

    def test_verify_catches_missing_entrypoint(self):
        manifest = self._manifest()
        generated = self.genesis.generate(manifest)
        source = generated["source"].replace(
            f"def {ENTRYPOINT_NAME}(", "def disabled_entrypoint(")
        regenerated = dict(
            generated,
            source=source,
            generated_sha256=hashlib.sha256(source.encode("utf-8")).hexdigest(),
        )
        verdict = self.genesis.verify(manifest, regenerated)
        self.assertFalse(verdict["verified"])
        self.assertIn("ENTRYPOINT_MISSING", verdict["failures"])

    def test_verify_catches_doctored_revision_constant(self):
        manifest = self._manifest(revision=2)
        generated = self.genesis.generate(manifest)
        source = generated["source"].replace("REVISION = 2", "REVISION = 99")
        regenerated = dict(
            generated,
            source=source,
            generated_sha256=hashlib.sha256(source.encode("utf-8")).hexdigest(),
        )
        verdict = self.genesis.verify(manifest, regenerated)
        self.assertFalse(verdict["verified"])
        self.assertIn("CONSTANT_REVISION_MISMATCH", verdict["failures"])

    def test_verify_catches_nondeterministic_source(self):
        manifest = self._manifest()
        generated = self.genesis.generate(manifest)
        # Valid python, entrypoint intact, but NOT what the generator produces.
        source = generated["source"] + "\nEXTRA = 1\n"
        regenerated = dict(
            generated,
            source=source,
            generated_sha256=hashlib.sha256(source.encode("utf-8")).hexdigest(),
        )
        verdict = self.genesis.verify(manifest, regenerated)
        self.assertFalse(verdict["verified"])
        self.assertIn("GENERATION_NONDETERMINISTIC", verdict["failures"])


class GenesisExecuteTests(GenesisSupport):

    def test_execute_runs_zero_arg_chain(self):
        manifest = self._manifest(("zero_one", "add_one"))
        generated = self.genesis.generate(manifest)
        result = self.genesis.execute(manifest, generated)
        self.assertTrue(result["executed"], result)
        self.assertIsNone(result["error"])
        self.assertEqual(result["value"], "2")  # zero_one() -> 1, add_one(1) -> 2
        self.assertEqual(len(result["trace"]), 2)

    def test_execute_reports_missing_argument_as_data(self):
        manifest = self._manifest(("add_one",))
        generated = self.genesis.generate(manifest)
        result = self.genesis.execute(manifest, generated)
        self.assertFalse(result["executed"])
        self.assertIn("STAGE_REQUIRES_ARG", result["error"])

    def test_execute_reports_not_callable_as_data(self):
        broken = GenesisManifest(
            genesis_id="g", revision=0, objective="x",
            registry_sha256=self.registry["registry_sha256"],
            stages=({"stage": 1, "role": "r", "capability_id": "m:K",
                     "module": _HELPER_MODULE, "qualname": "does_not_exist",
                     "kind": "function", "module_sha256": "0" * 64},),
        )
        generated = self.genesis.generate(broken)
        result = self.genesis.execute(broken, generated)
        self.assertFalse(result["executed"])
        self.assertIn("STAGE_NOT_CALLABLE", result["error"])


class GenesisLedgerTests(GenesisSupport):

    def test_next_revision_starts_at_zero(self):
        ledger = PersistentGenesisLedger(Path(self.ledger_dir) / "l.db")
        try:
            self.assertEqual(ledger.next_revision("genesis-x"), 0)
        finally:
            ledger.close()

    def test_record_and_latest_and_revision_drive(self):
        ledger = PersistentGenesisLedger(Path(self.ledger_dir) / "l.db")
        try:
            m0 = self._manifest(revision=0)
            ledger.record(manifest=m0, generated_sha256="a" * 64,
                          outcome=OUTCOME_VERIFIED_EXECUTED_OK)
            self.assertEqual(ledger.next_revision("genesis-test"), 1)
            m1 = self._manifest(revision=1, lessons=("boom",))
            ledger.record(manifest=m1, generated_sha256="b" * 64,
                          outcome=OUTCOME_VERIFIED_EXEC_FAILED, error="boom")
            self.assertEqual(ledger.next_revision("genesis-test"), 2)
            latest = ledger.latest("genesis-test")
            self.assertEqual(latest["manifest"]["revision"], 1)
            self.assertEqual(latest["outcome"], OUTCOME_VERIFIED_EXEC_FAILED)
            self.assertEqual(len(ledger.list_records("genesis-test")), 2)
        finally:
            ledger.close()


class GenesisCycleTests(GenesisSupport):
    """The full §7 loop: plan -> generate -> verify -> execute -> record -> revise."""

    def test_failed_cycle_feeds_lessons_into_next_cycle(self):
        ledger = PersistentGenesisLedger(Path(self.ledger_dir) / "l.db")
        try:
            first = self.genesis.run_cycle(
                genesis_id="genesis-loop", objective="chain",
                bindings=self._bindings(["add_one"]),  # requires arg -> fails
                ledger=ledger,
            )
            self.assertEqual(first["revision"], 0)
            self.assertEqual(first["outcome"], OUTCOME_VERIFIED_EXEC_FAILED)
            self.assertIn("STAGE_REQUIRES_ARG", first["error"])
            self.assertTrue(any("STAGE_REQUIRES_ARG" in l
                                for l in first["lessons_for_next"]))

            second = self.genesis.run_cycle(
                genesis_id="genesis-loop", objective="chain",
                bindings=self._bindings(["zero_one", "add_one"]),
                ledger=ledger,  # revision from ledger; lessons carried forward
                lessons=first["lessons_for_next"],
            )
            self.assertEqual(second["revision"], 1)  # ledger-driven revision
            self.assertEqual(second["outcome"], OUTCOME_VERIFIED_EXECUTED_OK)
            # lessons persist across revisions inside the manifest
            self.assertTrue(any("STAGE_REQUIRES_ARG" in l
                                for l in second["lessons_for_next"]))
            records = ledger.list_records("genesis-loop")
            self.assertEqual([r["manifest"]["revision"] for r in records], [0, 1])
        finally:
            ledger.close()

    def test_verify_failure_cycle_records_and_does_not_execute(self):
        ledger = PersistentGenesisLedger(Path(self.ledger_dir) / "l.db")
        try:
            manifest = self._manifest()
            generated = self.genesis.generate(manifest)
            broken = dict(generated, source=generated["source"] + "\n# tamper\n")
            verdict = self.genesis.verify(manifest, broken)
            self.assertFalse(verdict["verified"])
            ledger.record(manifest=manifest,
                          generated_sha256=verdict.get("generated_sha256", ""),
                          outcome=OUTCOME_VERIFY_FAILED,
                          error=";".join(verdict["failures"]))
            latest = ledger.latest("genesis-test")
            self.assertEqual(latest["outcome"], OUTCOME_VERIFY_FAILED)
            self.assertIn("GENERATED_SHA_MISMATCH", latest["error"])
        finally:
            ledger.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
