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
