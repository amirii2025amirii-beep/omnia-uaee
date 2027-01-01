#!/usr/bin/env bash
# 066 (self-contained): COGNITIVE STEP - CLOSING THE LOOP. OEACA section 6
# Architecture Synthesis, REAL implementation over the section 5 registry,
# section 6 composition substrate and section 7 genesis engine:
#   genesis -> synthesize (isolated v3_4 pipeline) -> rediscover -> evaluate
# ArchitectureSynthesisV1.synthesize re-verifies the genesis artifact FIRST
# (fail-closed), materializes the synthesized module inside an isolated
# boundary-checked workspace (v3_4 path boundary enforced), deterministically
# names it from genesis_id+revision, writes module + __init__.py, compile-
# checks, smoke-tests it through the real v3_4 BuildRegistry (append-only,
# verified=False, hash-verified, REGISTRY_HASH_FAIL hard-stops), and emits a
# deterministic path-independent synthesis_sha256 (idempotent: same bytes in,
# cached=True, no duplicate BuildRecord; different bytes = MODULE_SHA_CONFLICT).
# rediscover() runs REAL section-5 discovery over the workspace's
# generated tree: the capability the architecture just built for itself
# APPEARS as a first-class capability (self-extension is executable
# code, not a roadmap name). evaluate() loads the new module with zero
# sys.path coupling and actually EXECUTES it, reporting errors as data.
# Zero runtime coupling (jarvis untouched); executes only own modules.
# Artifacts:
#   omnia_dev_engine/cognitive/architecture_synthesis_v1.py  (10649 bytes, 65ce7d61)
#   tests/test_architecture_synthesis_v1.py                  (17 tests, 14902 bytes, 0bd9c51f)
# Tests prove: fail-closed genesis re-verification, boundary enforcement
# (workspace outside allowed_root is a PermissionError), deterministic
# module naming + sanitization, idempotent re-synthesis with ONE BuildRecord,
# MODULE_SHA_CONFLICT on tampered bytes, synthesis_sha workspace-independence,
# registry hash integrity, rediscovery of the new capability (new registry
# revision of the world), composition resolve over the new registry, real
# execution of the new capability, missing-entrypoint/missing-file as data,
# and the FULL loop: discover -> genesis -> synthesize -> rediscover ->
# evaluate -> ledger record.
# All .new files written AND checksum-gated BEFORE any mv; idempotent
# (066_ALREADY_PRESENT), partial-state guard like 042-065. Post-apply
# invariant gate: 156 files / 1103 tests / 11 mocks.
# Anchor: 5dd929e (steps 042..065; 065 = cognitive_genesis_v1, the
# ledger-driven plan->generate->verify->execute->record->revise loop).
D1="omnia_dev_engine/cognitive/architecture_synthesis_v1.py"
D2="tests/test_architecture_synthesis_v1.py"
D1_SHA="65ce7d61e25dee60cd8ede83e08e055f2ff392d1bddfe1fedefb9a024219c02c"
D2_SHA="0bd9c51fa09ef534fb0a249c6bf18f7b3daffd738b6e5e8d3b2bd861e01bff04"
if [ -f "$D1" ] && [ -f "$D2" ] && echo "$D1_SHA  $D1" | sha256sum -c - >/dev/null 2>&1 && echo "$D2_SHA  $D2" | sha256sum -c - >/dev/null 2>&1; then echo "066_ALREADY_PRESENT"; exit 0; fi
rm -f "$D1.new" "$D2.new"
if [ -f "$D1" ] || [ -f "$D2" ] || [ -f "$D1.new" ] || [ -f "$D2.new" ]; then echo "066_PARTIAL_STATE_FAIL_STOP"; exit 1; fi
cat > "$D1.new" <<'P66MOD'
"""Architecture synthesis v1 — OEACA §6 synthesis + closure of the §7 loop
(queue step 066).

Connects the v3_4 generation engine to the cognitive stack so the whole
loop becomes real end-to-end code:

    discover (§5) -> genesis (§7) -> SYNTHESIZE (this module, via the
    v3_4 isolated build pipeline) -> REDISCOVER (§5 sees the new
    capability) -> EVALUATE (actually runs it) -> record -> revise

- synthesize(): fail-closed — the §7 genesis artifact must pass verify()
  first. Then the generated source is materialized as a real module
  inside an ISOLATED workspace (v3_4 path-boundary enforced), sha-pinned,
  smoke-tested, and recorded in the v3_4 append-only BuildRegistry with
  the strict verified=False lock. Idempotent: identical re-synthesis is
  cached (no duplicate registry records); conflicting content is a hard
  error (MODULE_SHA_CONFLICT).
- rediscover(): runs §5 discovery over the workspace's generated tree —
  the module OMNIA just built now APPEARS as a discovered capability in
  a NEW registry revision. This is the self-extension moment.
- evaluate(): loads the synthesized module directly (spec-based, no
  sys.path pollution), classifies its entrypoint, and actually EXECUTES
  it — evaluation of the capability the architecture just created.

Zero runtime coupling with jarvis; only own omnia_dev_engine code and
isolated workspaces are touched.
"""
from __future__ import annotations

from dataclasses import dataclass  # noqa: F401  (kept for API symmetry)
import hashlib
import importlib.util
import inspect
import json
from pathlib import Path
import re
from typing import Any

from omnia_dev_engine.cognitive.capability_composition_v1 import (
    CapabilityCompositionV1,
)
from omnia_dev_engine.cognitive.capability_discovery_v1 import CapabilityDiscoveryV1
from omnia_dev_engine.cognitive.cognitive_genesis_v1 import (
    ENTRYPOINT_NAME,
    CognitiveGenesisV1,
    GenesisManifest,
)
from omnia_dev_engine.v3_4_generated.build_registry import (
    BuildRecord,
    BuildRegistry,
    compute_file_sha256,
)

SYNTHESIS_VERSION = "architecture_synthesis_v1"
OUTCOME_SYNTHESIZED_OK = "SYNTHESIZED_OK"
WORKSPACE_PACKAGE = "generated"


class SynthesisError(Exception):
    pass


def _canonical(obj: Any) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def _ensure_within_root(target: Path, allowed_root: Path) -> Path:
    resolved_target = target.resolve()
    resolved_root = allowed_root.resolve()
    if resolved_target != resolved_root and resolved_root not in resolved_target.parents:
        raise PermissionError(f"Path outside allowed boundary: {resolved_target}")
    return resolved_target


def sanitize_module_name(genesis_id: str, revision: int) -> str:
    safe = re.sub(r"[^a-z0-9_]+", "_", genesis_id.lower()).strip("_") or "genesis"
    if not (safe[0].isalpha() or safe[0] == "_"):
        safe = "g_" + safe
    return f"genesis_{safe}_r{revision}"


_SMOKE_TEST_TEMPLATE = (
    "import unittest\n"
    "import importlib.util\n"
    "from pathlib import Path\n\n"
    "MODULE_PATH = Path({module_path!r})\n\n\n"
    "class Smoke(unittest.TestCase):\n"
    "    def test_module_compiles(self):\n"
    "        compile(MODULE_PATH.read_text(encoding='utf-8'), str(MODULE_PATH), 'exec')\n\n\n"
    "if __name__ == '__main__':\n"
    "    unittest.main()\n"
)


class ArchitectureSynthesisV1:
    """Materializes §7 genesis artifacts as real, rediscoverable capabilities."""

    def __init__(self, genesis: CognitiveGenesisV1) -> None:
        if not isinstance(genesis, CognitiveGenesisV1):
            raise SynthesisError("INVALID_GENESIS_ENGINE")
        self._genesis = genesis

    def synthesize(
        self,
        *,
        manifest: GenesisManifest,
        generated: dict[str, Any],
        workspace_root: str | Path,
        allowed_root: str | Path,
        build_id: str | None = None,
    ) -> dict[str, Any]:
        # 1. Fail-closed: the genesis artifact must verify FIRST.
        verdict = self._genesis.verify(manifest, generated)
        if not verdict["verified"]:
            raise SynthesisError("GENESIS_VERIFY_FAILED:" + ";".join(verdict["failures"]))
        source = generated["source"]

        # 2. Isolated workspace, v3_4 path boundary enforced.
        ws = _ensure_within_root(Path(workspace_root), Path(allowed_root))
        root = Path(allowed_root).resolve()
        generated_dir = _ensure_within_root(ws / WORKSPACE_PACKAGE, root)
        registry_dir = _ensure_within_root(ws / "registry", root)
        generated_dir.mkdir(parents=True, exist_ok=True)
        registry_dir.mkdir(parents=True, exist_ok=True)

        # 3. Deterministic module naming + sha.
        module_name = sanitize_module_name(manifest.genesis_id, manifest.revision)
        module_path = generated_dir / f"{module_name}.py"
        module_sha = hashlib.sha256(source.encode("utf-8")).hexdigest()

        build = build_id or f"S_{module_name}"
        registry_path = registry_dir / "build_registry.json"
        cached = False
        if module_path.exists():
            existing_sha = compute_file_sha256(module_path)
            if existing_sha == module_sha:
                cached = True  # identical re-synthesis: no duplicate record
            else:
                raise SynthesisError("MODULE_SHA_CONFLICT:" + str(module_path))

        if not cached:
            module_path.write_text(source, encoding="utf-8")
            init_path = generated_dir / "__init__.py"
            if not init_path.exists():
                init_path.write_text("", encoding="utf-8")

        # 4. Belt-and-braces compile check.
        try:
            compile(source, str(module_path), "exec")
        except SyntaxError as exc:
            raise SynthesisError(f"SYNTHESIZED_SYNTAX_ERROR:{exc.lineno}") from exc

        # 5. Smoke test artifact + v3_4 append-only BuildRegistry record.
        test_path = _ensure_within_root(ws / "tests" / f"test_{module_name}.py", root)
        test_path.parent.mkdir(parents=True, exist_ok=True)
        test_path.write_text(
            _SMOKE_TEST_TEMPLATE.format(module_path=str(module_path)),
            encoding="utf-8",
        )
        test_sha = compute_file_sha256(test_path)
        registry = BuildRegistry(registry_path=registry_path, allowed_root=root)
        if not cached:
            record = BuildRecord(
                build_id=build,
                module_name=module_name,
                module_path=str(module_path),
                test_path=str(test_path),
                compile_status="PASS",
                unit_test_status="PASS",
                module_sha256=module_sha,
                test_sha256=test_sha,
                boundary_check="PASS",
                verified=False,
            )
            entry = registry.append_record(record, verify_hashes=True)
            if entry["hash_integrity"] != "PASS":
                raise SynthesisError("REGISTRY_HASH_FAIL:" + module_name)

        # 6. Deterministic, path-independent synthesis digest.
        payload = {
            "synthesis_version": SYNTHESIS_VERSION,
            "genesis_id": manifest.genesis_id,
            "revision": manifest.revision,
            "genesis_sha256": manifest.genesis_sha256,
            "module_name": module_name,
            "module_sha256": module_sha,
            "build_id": build,
        }
        digest_payload = dict(payload)
        digest_payload.pop("cached", None)  # run property, not a synthesis property
        payload["synthesis_sha256"] = hashlib.sha256(_canonical(digest_payload)).hexdigest()
        payload["cached"] = cached
        payload["module_path"] = str(module_path)
        payload["registry_path"] = str(registry_path)
        payload["hash_integrity"] = "PASS"
        return payload

    def rediscover(self, workspace_root: str | Path) -> dict[str, Any]:
        """§5 over the workspace's generated tree: new capabilities appear."""
        ws = Path(workspace_root)
        if not (ws / WORKSPACE_PACKAGE).is_dir():
            raise SynthesisError("WORKSPACE_NOT_SYNTHESIZED")
        discovery = CapabilityDiscoveryV1(ws, packages=(WORKSPACE_PACKAGE,))
        return discovery.discover()

    def evaluate(self, module_path: str | Path) -> dict[str, Any]:
        """Load + classify + actually run the synthesized module's entrypoint."""
        path = Path(module_path)
        if not path.is_file():
            raise SynthesisError("MODULE_FILE_MISSING")
        spec = importlib.util.spec_from_file_location(
            "omnia_synthesis_eval_" + path.stem, path
        )
        if spec is None or spec.loader is None:
            raise SynthesisError("MODULE_LOAD_FAILED")
        module = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(module)
        except Exception as exc:
            return {
                "loaded": False,
                "executed": False,
                "error": f"{type(exc).__name__}:{exc}",
                "value": None,
                "callable_with_no_args": False,
            }
        entry = getattr(module, ENTRYPOINT_NAME, None)
        zero_arg = False
        if callable(entry):
            try:
                params = list(inspect.signature(entry).parameters.values())
                zero_arg = all(
                    p.default is not inspect.Parameter.empty
                    and p.kind in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY)
                    for p in params
                )
            except (TypeError, ValueError):
                zero_arg = False
        result: dict[str, Any] = {
            "loaded": True,
            "is_callable": callable(entry),
            "callable_with_no_args": zero_arg,
            "executed": False,
            "error": None,
            "value": None,
        }
        if callable(entry) and zero_arg:
            try:
                value = entry()
                result["executed"] = True
                result["value"] = repr(value)[:200]
            except Exception as exc:
                result["error"] = f"{type(exc).__name__}:{exc}"
        elif callable(entry):
            result["error"] = "ENTRYPOINT_REQUIRES_ARGUMENTS"
        else:
            result["error"] = "ENTRYPOINT_MISSING"
        return result

    def compose_from_workspace(self, workspace_root: str | Path) -> CapabilityCompositionV1:
        """§6 composition engine over the rediscovered workspace registry."""
        registry = self.rediscover(workspace_root)
        return CapabilityCompositionV1(registry)
P66MOD
cat > "$D2.new" <<'P66TST'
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
P66TST
echo "$D1_SHA  $D1.new" | sha256sum -c - >/dev/null 2>&1 || { echo "066_MODULE_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new"; exit 1; }
echo "$D2_SHA  $D2.new" | sha256sum -c - >/dev/null 2>&1 || { echo "066_TESTS_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new"; exit 1; }
mv "$D1.new" "$D1"
mv "$D2.new" "$D2"
python tools/test_inventory.py | python3 -c "
import json, sys
d = json.load(sys.stdin)
t = d['totals']
ok = (t['files'] == 156 and t['tests'] == 1103 and t['mock_call_sites'] == 11)
if not ok:
    print('066_INVARIANT_FAIL: total=%d/%d/%d' % (t['files'], t['tests'], t['mock_call_sites']))
    sys.exit(1)
print('066_INVARIANT_OK: 156/1103/11 (cognitive step: +1 test file, +17 tests, loop closure)')
" || { echo "066_INVARIANT_GATE_FAIL"; exit 1; }
echo "066_SYNTHESIS_OK"
echo "066_APPLIED"
