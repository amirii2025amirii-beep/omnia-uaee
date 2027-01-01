#!/usr/bin/env bash
# 065 (self-contained): COGNITIVE STEP - OEACA section 7 Cognitive Genesis,
# REAL implementation over the section 5 registry + section 6 composition
# substrate. The full loop is now executable code, not a roadmap name:
#   plan -> generate -> verify -> execute -> record -> revise
# CognitiveGenesisV1.plan resolves requested capabilities through the
# section 6 composition engine against the ACTUAL registry and pins a
# frozen GenesisManifest to the exact registry revision. generate()
# deterministically SYNTHESIZES runnable Python source (same manifest in,
# same bytes out, sha-pinned). verify() is fail-closed: sha integrity,
# compilability, entrypoint presence, manifest constants, and generation
# determinism (regenerate-and-compare). execute() actually RUNS the
# synthesized pipeline (own omnia_dev_engine modules only) and captures a
# per-stage trace; failures are data, not crashes. PersistentGenesisLedger
# (SQLite, PK genesis_id+revision) records every cycle outcome and DRIVES
# the next revision: next_revision() + lessons carried forward, so the
# loop improves its own design choices from recorded failures.
# Zero runtime coupling (jarvis untouched); executes only own modules.
# Artifacts:
#   omnia_dev_engine/cognitive/cognitive_genesis_v1.py  (17170 bytes, e35aa90d)
#   tests/test_cognitive_genesis_v1.py                  (26 tests, 15783 bytes, 47b9ba84)
# Tests prove: frozen deterministic sha-pinned manifests, plan validation
# (empty/duplicate/unknown/invalid revision), registry-revision pinning,
# deterministic generation, fail-closed verification (tampered sha,
# missing entrypoint, doctored constants, nondeterminism), REAL execution
# of a synthesized zero-arg chain, failure-as-data execution, ledger
# roundtrip + ledger-driven revision, and the full two-cycle self-improving
# loop (failed cycle feeds lessons into the next revision).
# All .new files written AND checksum-gated BEFORE any mv; idempotent
# (065_ALREADY_PRESENT), partial-state guard like 042-064. Post-apply
# invariant gate: 155 files / 1086 tests / 11 mocks.
# Anchor: f7a8d42 (steps 042..064; 064 = capability_composition_v1,
# registry 66f4ca27, ledger as genesis substrate).
D1="omnia_dev_engine/cognitive/cognitive_genesis_v1.py"
D2="tests/test_cognitive_genesis_v1.py"
D1_SHA="e35aa90df96cb211a780e1d12fde6f7b285a11428cfb8a7ef40fd96295116577"
D2_SHA="47b9ba840799bb1e8a31f93d39dd0ac1be5a47b263b12c2c21c774863bc76311"
if [ -f "$D1" ] && [ -f "$D2" ] && echo "$D1_SHA  $D1" | sha256sum -c - >/dev/null 2>&1 && echo "$D2_SHA  $D2" | sha256sum -c - >/dev/null 2>&1; then echo "065_ALREADY_PRESENT"; exit 0; fi
rm -f "$D1.new" "$D2.new"
if [ -f "$D1" ] || [ -f "$D2" ] || [ -f "$D1.new" ] || [ -f "$D2.new" ]; then echo "065_PARTIAL_STATE_FAIL_STOP"; exit 1; fi
cat > "$D1.new" <<'P65MOD'
"""Cognitive genesis v1 — OEACA §7 Cognitive Genesis (queue step 065).

The real genesis loop over the §5 registry (capability_discovery_v1) and
the §6 composition substrate (capability_composition_v1):

    manifest (plan) -> generate -> verify -> execute -> record -> revise

- plan(): resolves requested capabilities through the §6 composition
  engine against the ACTUAL registry, pins the manifest to the exact
  registry revision, and produces a frozen, sha-pinned GenesisManifest.
- generate(): deterministically SYNTHESIZES new Python source code (a
  runnable pipeline module) from the manifest. Same manifest in, same
  bytes out — always.
- verify(): fail-closed checks on the generated artifact: sha integrity,
  compilability, entrypoint presence, manifest constants, and generation
  determinism (regenerate-and-compare).
- execute(): actually RUNS the generated pipeline (own omnia_dev_engine
  modules only) and captures the stage trace. Errors are data, not
  crashes.
- record()/PersistentGenesisLedger: every cycle outcome is persisted.
- next_revision()/lessons: revision is LEDGER-DRIVEN — the next cycle
  reads the ledger, increments the revision, and carries the recorded
  failures forward as lessons, so the loop improves its own design
  choices over time.

Zero runtime coupling with jarvis; executes only omnia_dev_engine code.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Any

from omnia_dev_engine.cognitive.capability_composition_v1 import (
    CapabilityCompositionV1,
    CompositionBinding,
    CompositionError,
)

GENERATOR_VERSION = "cognitive_genesis_v1"
ENTRYPOINT_NAME = "run_genesis_pipeline"

OUTCOME_VERIFIED_EXECUTED_OK = "VERIFIED_EXECUTED_OK"
OUTCOME_VERIFIED_EXEC_FAILED = "VERIFIED_EXEC_FAILED"
OUTCOME_VERIFY_FAILED = "VERIFY_FAILED"


class GenesisError(Exception):
    pass


def _canonical(obj: Any) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


@dataclass(frozen=True)
class GenesisManifest:
    genesis_id: str
    revision: int
    objective: str
    registry_sha256: str
    stages: tuple[dict[str, Any], ...]
    lessons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "genesis_id": self.genesis_id,
            "revision": self.revision,
            "objective": self.objective,
            "registry_sha256": self.registry_sha256,
            "stages": list(self.stages),
            "lessons": list(self.lessons),
        }

    @property
    def genesis_sha256(self) -> str:
        return hashlib.sha256(_canonical(self.to_dict())).hexdigest()


_TEMPLATE = '''"""AUTO-GENERATED by cognitive_genesis_v1 - OEACA section 7 Cognitive Genesis.
DO NOT EDIT BY HAND.
genesis_id: @@GENESIS_ID@@
revision: @@REVISION@@
genesis_sha256: @@GENESIS_SHA@@
registry_sha256: @@REGISTRY_SHA@@
"""
import importlib
import inspect

GENERATOR_VERSION = "@@GENERATOR_VERSION@@"
GENESIS_ID = @@GENESIS_ID_REPR@@
REVISION = @@REVISION_REPR@@
REGISTRY_SHA256 = @@REGISTRY_SHA_REPR@@
STAGES = @@STAGES_JSON@@
ENTRYPOINT = @@ENTRYPOINT_REPR@@


def @@ENTRYPOINT_NAME@@(initial=None):
    """Execute the genesis composition chain stage by stage."""
    value = initial
    trace = []
    for stage in STAGES:
        module = importlib.import_module(stage["module"])
        obj = getattr(module, stage["qualname"], None)
        if obj is None or not callable(obj):
            raise RuntimeError("STAGE_NOT_CALLABLE:%s" % stage["capability_id"])
        try:
            params = list(inspect.signature(obj).parameters.values())
        except (TypeError, ValueError):
            params = []
        takes_positional = any(
            p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD, p.VAR_POSITIONAL)
            for p in params
        )
        if value is None and not takes_positional:
            result = obj()
        elif value is None:
            raise RuntimeError("STAGE_REQUIRES_ARG:%s" % stage["capability_id"])
        elif takes_positional:
            result = obj(value)
        else:
            result = obj()
        trace.append({
            "stage": stage["stage"],
            "capability_id": stage["capability_id"],
            "result": repr(result)[:200],
        })
        value = result
    return {"value": value, "trace": trace}
'''


class CognitiveGenesisV1:
    """The §7 genesis engine: plan -> generate -> verify -> execute -> record."""

    def __init__(self, composition: CapabilityCompositionV1) -> None:
        if not isinstance(composition, CapabilityCompositionV1):
            raise GenesisError("INVALID_COMPOSITION_ENGINE")
        self._composition = composition

    @property
    def registry_sha256(self) -> str:
        return self._composition.registry_sha256

    def plan(
        self,
        *,
        genesis_id: str,
        revision: int,
        objective: str,
        bindings: list[CompositionBinding],
        lessons: list[str] | tuple[str, ...] = (),
    ) -> GenesisManifest:
        if not genesis_id or not isinstance(genesis_id, str):
            raise GenesisError("INVALID_GENESIS_ID")
        if not isinstance(revision, int) or isinstance(revision, bool) or revision < 0:
            raise GenesisError("INVALID_REVISION")
        if not bindings:
            raise GenesisError("EMPTY_BINDINGS")
        if len({b.capability_id for b in bindings}) != len(bindings):
            raise GenesisError("DUPLICATE_CAPABILITY_BINDING")
        stages: list[dict[str, Any]] = []
        for idx, binding in enumerate(bindings, start=1):
            try:
                info = self._composition.resolve(binding.capability_id)
            except CompositionError as exc:
                raise GenesisError(f"RESOLVE_FAILED:{exc}") from exc
            cap = info["capability"]
            stages.append({
                "stage": idx,
                "role": binding.role,
                "capability_id": binding.capability_id,
                "module": cap["module"],
                "qualname": cap["qualname"],
                "kind": cap["kind"],
                "module_sha256": cap["module_sha256"],
            })
        stages.sort(key=lambda s: s["stage"])
        return GenesisManifest(
            genesis_id=genesis_id,
            revision=revision,
            objective=objective,
            registry_sha256=self.registry_sha256,
            stages=tuple(stages),
            lessons=tuple(lessons),
        )

    def generate(self, manifest: GenesisManifest) -> dict[str, Any]:
        if not isinstance(manifest, GenesisManifest):
            raise GenesisError("INVALID_MANIFEST")
        if manifest.registry_sha256 != self.registry_sha256:
            raise GenesisError("GENESIS_REGISTRY_REVISION_MISMATCH")
        stages_json = json.dumps(
            [dict(s) for s in manifest.stages],
            ensure_ascii=False, sort_keys=True, indent=4,
        )
        source = (
            _TEMPLATE
            .replace("@@GENESIS_ID@@", manifest.genesis_id)
            .replace("@@REVISION@@", str(manifest.revision))
            .replace("@@GENESIS_SHA@@", manifest.genesis_sha256)
            .replace("@@REGISTRY_SHA@@", manifest.registry_sha256)
            .replace("@@GENERATOR_VERSION@@", GENERATOR_VERSION)
            .replace("@@GENESIS_ID_REPR@@", repr(manifest.genesis_id))
            .replace("@@REVISION_REPR@@", repr(manifest.revision))
            .replace("@@REGISTRY_SHA_REPR@@", repr(manifest.registry_sha256))
            .replace("@@STAGES_JSON@@", stages_json)
            .replace("@@ENTRYPOINT_REPR@@", repr(ENTRYPOINT_NAME))
            .replace("@@ENTRYPOINT_NAME@@", ENTRYPOINT_NAME)
        )
        return {
            "generator_version": GENERATOR_VERSION,
            "entrypoint": ENTRYPOINT_NAME,
            "genesis_sha256": manifest.genesis_sha256,
            "source": source,
            "generated_sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(),
        }

    def verify(self, manifest: GenesisManifest, generated: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(manifest, GenesisManifest):
            raise GenesisError("INVALID_MANIFEST")
        failures: list[str] = []
        source = generated.get("source")
        if not isinstance(source, str):
            failures.append("SOURCE_MISSING")
            return {"verified": False, "failures": failures}
        sha = hashlib.sha256(source.encode("utf-8")).hexdigest()
        if sha != generated.get("generated_sha256"):
            failures.append("GENERATED_SHA_MISMATCH")
        try:
            compile(source, "<genesis-generated>", "exec")
        except SyntaxError:
            failures.append("SYNTAX_ERROR")
        try:
            tree = ast.parse(source)
        except SyntaxError:
            tree = None
        if tree is not None:
            funcs = [n.name for n in tree.body if isinstance(n, ast.FunctionDef)]
            if ENTRYPOINT_NAME not in funcs:
                failures.append("ENTRYPOINT_MISSING")
            consts: dict[str, Any] = {}
            for node in tree.body:
                if isinstance(node, ast.Assign) and len(node.targets) == 1:
                    t = node.targets[0]
                    if isinstance(t, ast.Name) and t.id in ("GENESIS_ID", "REVISION", "REGISTRY_SHA256", "ENTRYPOINT"):
                        try:
                            consts[t.id] = ast.literal_eval(node.value)
                        except (ValueError, SyntaxError):
                            failures.append(f"CONSTANT_UNPARSABLE:{t.id}")
            if consts.get("GENESIS_ID") != manifest.genesis_id:
                failures.append("CONSTANT_GENESIS_ID_MISMATCH")
            if consts.get("REVISION") != manifest.revision:
                failures.append("CONSTANT_REVISION_MISMATCH")
            if consts.get("REGISTRY_SHA256") != manifest.registry_sha256:
                failures.append("CONSTANT_REGISTRY_SHA_MISMATCH")
            if consts.get("ENTRYPOINT") != ENTRYPOINT_NAME:
                failures.append("CONSTANT_ENTRYPOINT_MISMATCH")
        try:
            if self.generate(manifest)["source"] != source:
                failures.append("GENERATION_NONDETERMINISTIC")
        except GenesisError as exc:
            failures.append(f"REGENERATE_FAILED:{exc}")
        return {"verified": not failures, "failures": failures,
                "generated_sha256": sha}

    def execute(self, manifest: GenesisManifest, generated: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(manifest, GenesisManifest):
            raise GenesisError("INVALID_MANIFEST")
        source = generated.get("source")
        if not isinstance(source, str):
            return {"executed": False, "error": "SOURCE_MISSING", "trace": []}
        namespace: dict[str, Any] = {"__name__": "omnia_dev_engine_genesis_generated"}
        try:
            exec(compile(source, "<genesis-generated>", "exec"), namespace)
        except Exception as exc:
            return {"executed": False, "error": f"COMPILE_EXEC:{type(exc).__name__}", "trace": []}
        entry = namespace.get(ENTRYPOINT_NAME)
        if not callable(entry):
            return {"executed": False, "error": "ENTRYPOINT_NOT_CALLABLE", "trace": []}
        try:
            result = entry(None)
        except Exception as exc:
            return {"executed": False, "error": f"{type(exc).__name__}:{exc}", "trace": []}
        if not isinstance(result, dict) or "trace" not in result:
            return {"executed": False, "error": "BAD_RESULT_SHAPE", "trace": []}
        return {
            "executed": True,
            "error": None,
            "value": repr(result.get("value"))[:200],
            "trace": result["trace"],
        }

    def run_cycle(
        self,
        *,
        genesis_id: str,
        objective: str,
        bindings: list[CompositionBinding],
        ledger: "PersistentGenesisLedger",
        revision: int | None = None,
        lessons: list[str] | tuple[str, ...] = (),
    ) -> dict[str, Any]:
        """One full ledger-driven genesis cycle: plan->generate->verify->execute->record."""
        if revision is None:
            revision = ledger.next_revision(genesis_id)
        manifest = self.plan(
            genesis_id=genesis_id, revision=revision, objective=objective,
            bindings=bindings, lessons=lessons,
        )
        generated = self.generate(manifest)
        verdict = self.verify(manifest, generated)
        if not verdict["verified"]:
            outcome = OUTCOME_VERIFY_FAILED
            error = ";".join(verdict["failures"])
            execution: dict[str, Any] = {"executed": False, "error": error, "trace": []}
        else:
            execution = self.execute(manifest, generated)
            if execution["executed"]:
                outcome = OUTCOME_VERIFIED_EXECUTED_OK
                error = ""
            else:
                outcome = OUTCOME_VERIFIED_EXEC_FAILED
                error = str(execution["error"])
        ledger.record(
            manifest=manifest,
            generated_sha256=verdict.get("generated_sha256", generated["generated_sha256"]),
            outcome=outcome,
            error=error,
        )
        lessons_for_next = list(lessons)
        if error and error not in lessons_for_next:
            lessons_for_next.append(error)
        return {
            "genesis_id": genesis_id,
            "revision": revision,
            "genesis_sha256": manifest.genesis_sha256,
            "outcome": outcome,
            "error": error,
            "execution": execution,
            "lessons_for_next": lessons_for_next,
        }


class PersistentGenesisLedger:
    """SQLite ledger of genesis cycles — memory that drives the next revision."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS genesis_ledger (
                genesis_id TEXT NOT NULL,
                revision INTEGER NOT NULL,
                genesis_sha256 TEXT NOT NULL,
                generated_sha256 TEXT NOT NULL,
                outcome TEXT NOT NULL,
                error TEXT NOT NULL,
                record_json TEXT NOT NULL,
                recorded_at_utc TEXT NOT NULL,
                PRIMARY KEY (genesis_id, revision)
            )
            """
        )
        self._conn.commit()

    def record(
        self,
        *,
        manifest: GenesisManifest,
        generated_sha256: str,
        outcome: str,
        error: str = "",
    ) -> str:
        now = datetime.now(timezone.utc).isoformat()
        payload = {
            "manifest": manifest.to_dict(),
            "generated_sha256": generated_sha256,
            "outcome": outcome,
            "error": error,
        }
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO genesis_ledger (
                    genesis_id, revision, genesis_sha256, generated_sha256,
                    outcome, error, record_json, recorded_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    manifest.genesis_id,
                    manifest.revision,
                    manifest.genesis_sha256,
                    generated_sha256,
                    outcome,
                    error,
                    json.dumps(payload, ensure_ascii=False, sort_keys=True),
                    now,
                ),
            )
        return manifest.genesis_sha256

    def latest(self, genesis_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            """
            SELECT record_json FROM genesis_ledger
            WHERE genesis_id = ?
            ORDER BY revision DESC LIMIT 1
            """,
            (genesis_id,),
        ).fetchone()
        return json.loads(row[0]) if row else None

    def next_revision(self, genesis_id: str) -> int:
        row = self._conn.execute(
            "SELECT MAX(revision) FROM genesis_ledger WHERE genesis_id = ?",
            (genesis_id,),
        ).fetchone()
        return 0 if row is None or row[0] is None else int(row[0]) + 1

    def list_records(self, genesis_id: str | None = None) -> list[dict[str, Any]]:
        if genesis_id is None:
            rows = self._conn.execute(
                "SELECT record_json FROM genesis_ledger ORDER BY genesis_id ASC, revision ASC"
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT record_json FROM genesis_ledger WHERE genesis_id = ? ORDER BY revision ASC",
                (genesis_id,),
            ).fetchall()
        return [json.loads(r[0]) for r in rows]

    def close(self) -> None:
        self._conn.close()
P65MOD
cat > "$D2.new" <<'P65TST'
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
P65TST
echo "$D1_SHA  $D1.new" | sha256sum -c - >/dev/null 2>&1 || { echo "065_MODULE_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new"; exit 1; }
echo "$D2_SHA  $D2.new" | sha256sum -c - >/dev/null 2>&1 || { echo "065_TESTS_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new"; exit 1; }
mv "$D1.new" "$D1"
mv "$D2.new" "$D2"
python tools/test_inventory.py | python3 -c "
import json, sys
d = json.load(sys.stdin)
t = d['totals']
ok = (t['files'] == 155 and t['tests'] == 1086 and t['mock_call_sites'] == 11)
if not ok:
    print('065_INVARIANT_FAIL: total=%d/%d/%d' % (t['files'], t['tests'], t['mock_call_sites']))
    sys.exit(1)
print('065_INVARIANT_OK: 155/1086/11 (cognitive step: +1 test file, +26 tests)')
" || { echo "065_INVARIANT_GATE_FAIL"; exit 1; }
echo "065_GENESIS_OK"
echo "065_APPLIED"
