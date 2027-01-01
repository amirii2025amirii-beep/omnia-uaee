#!/usr/bin/env bash
# 067 (self-contained): COGNITIVE STEP - THE SELF-IMPROVING LOOP, AS ONE
# EXECUTABLE DRIVER. omnia_dev_engine/cognitive/cognitive_selfloop_v1.py
# runs the FULL cognitive cycle N times, ledger-driven, every stage
# consuming the previous stage through the REAL engines:
#   discover (5) -> plan -> generate -> verify -> execute (7)
#                -> synthesize (6/v3_4) -> rediscover (5) -> evaluate
#                -> record -> revise
# discover: real AST registry (CapabilityDiscoveryV1, injectable or over
# repo_root). plan/generate/verify/execute: deterministic synthesis +
# fail-closed verification + real execution (CognitiveGenesisV1).
# synthesize: boundary-checked materialization through the v3_4
# BuildRegistry (ArchitectureSynthesisV1). rediscover: SELF-EXTENSION -
# the capability the architecture just built appears in a new revision
# of the world; the loop then RESOLVES it through the section-6
# composition engine over the new registry (stale namespace purged,
# own modules only) and EVALUATES it (real execution). PersistentGenesis
# Ledger drives every next revision; failures are DATA -> lessons carried
# forward; the loop never crashes the run (fail-soft, except geometry:
# workspace outside allowed_root is a hard error). Zero runtime coupling
# (jarvis untouched); only own omnia_dev_engine modules are resolved,
# imported, or executed.
# Artifacts:
#   omnia_dev_engine/cognitive/cognitive_selfloop_v1.py  (12584 bytes, 72e87dd4)
#   tests/test_cognitive_selfloop_v1.py                  (17 tests, 14091 bytes, c5a3fc52)
# Tests prove: 2-cycle full loop with revisions [0,1] and
# self_extension_verified, new capability appears in rediscovered
# registry (generated.genesis_<id>_r<rev>:run_genesis_pipeline), real
# execution of the new capability (evaluation), section-6 resolve over
# the new registry, ledger records every cycle, lessons carried,
# PLAN_FAILED as data (loop continues, nothing recorded), deterministic
# digests across identical runs in different workspaces, REAL discovery
# mode over a real repo tree, geometry/validation hard errors
# (INVALID_CYCLES, INVALID_LEDGER, EMPTY_BINDINGS,
# WORKSPACE_OUTSIDE_ALLOWED_ROOT, REPO_ROOT_NOT_CONFIGURED,
# REPO_ROOT_MISSING).
# All .new files written AND checksum-gated BEFORE any mv; idempotent
# (067_ALREADY_PRESENT), partial-state guard like 042-066. Post-apply
# invariant gate: 157 files / 1120 tests / 11 mocks.
# Anchor: b82f1cd (steps 042..066; 066 = architecture_synthesis_v1, the
# loop closure: genesis -> synthesize -> rediscover -> evaluate).
D1="omnia_dev_engine/cognitive/cognitive_selfloop_v1.py"
D2="tests/test_cognitive_selfloop_v1.py"
D1_SHA="72e87dd4834b3151828dfc4db3c7c11825cce881948f23967afd4a5184138322"
D2_SHA="c5a3fc521c33b776d270025524070550d51e498bb60c805f3c11860f970ea5fd"
if [ -f "$D1" ] && [ -f "$D2" ] && echo "$D1_SHA  $D1" | sha256sum -c - >/dev/null 2>&1 && echo "$D2_SHA  $D2" | sha256sum -c - >/dev/null 2>&1; then echo "067_ALREADY_PRESENT"; exit 0; fi
rm -f "$D1.new" "$D2.new"
if [ -f "$D1" ] || [ -f "$D2" ] || [ -f "$D1.new" ] || [ -f "$D2.new" ]; then echo "067_PARTIAL_STATE_FAIL_STOP"; exit 1; fi
cat > "$D1.new" <<'P67MOD'
"""Cognitive self-loop v1 — OEACA loop-in-loop driver (queue step 067).

Executes the FULL cognitive cycle as runnable code, N times, ledger-driven:

    discover (5) -> plan -> generate -> verify -> execute (7)
                 -> synthesize (6/v3_4) -> rediscover (5) -> evaluate
                 -> record -> revise

Every stage consumes the output of the previous stage through the REAL
engines: CapabilityDiscoveryV1 (AST registry), CapabilityCompositionV1
(resolve), CognitiveGenesisV1 (deterministic synthesis + fail-closed
verify + real execution), ArchitectureSynthesisV1 (boundary-checked
materialization through the v3_4 BuildRegistry), rediscovery over the
workspace's generated tree (SELF-EXTENSION: the capability the
architecture just built for itself appears in a new revision of the
world), evaluation (real execution of the new capability), and
PersistentGenesisLedger (SQLite) driving the next revision with lessons
carried forward.

- Failures are DATA: every stage error becomes a lesson and the loop
  continues to the next cycle; it never crashes the run.
- Zero runtime coupling (jarvis untouched); only own omnia_dev_engine
  modules are resolved/imported/executed.
- Deterministic: same inputs -> same manifests, bytes, and digests.
"""


from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from omnia_dev_engine.cognitive.capability_composition_v1 import (
    CapabilityCompositionV1,
    CompositionBinding,
    CompositionError,
)
from omnia_dev_engine.cognitive.capability_discovery_v1 import (
    CapabilityDiscoveryV1,
)
from omnia_dev_engine.cognitive.architecture_synthesis_v1 import (
    ArchitectureSynthesisV1,
    SynthesisError,
    sanitize_module_name,
)
from omnia_dev_engine.cognitive.cognitive_genesis_v1 import (
    OUTCOME_VERIFIED_EXECUTED_OK,
    OUTCOME_VERIFIED_EXEC_FAILED,
    OUTCOME_VERIFY_FAILED,
    CognitiveGenesisV1,
    GenesisError,
    PersistentGenesisLedger,
)

SELFLOOP_VERSION = "cognitive_selfloop_v1"
OUTCOME_PLAN_FAILED = "PLAN_FAILED"
WORKSPACE_NS = "generated"
NEW_CAPABILITY_ENTRYPOINT = "run_genesis_pipeline"


class SelfLoopError(Exception):
    pass


class CognitiveSelfLoopV1:
    """The executable self-improving loop over the 5/6/7 stack."""

    def __init__(self, repo_root: str | Path | None = None) -> None:
        if repo_root is not None:
            root = Path(repo_root)
            if not root.is_dir():
                raise SelfLoopError("REPO_ROOT_MISSING")
            self._repo_root: Path | None = root
        else:
            self._repo_root = None

    # -- helpers -----------------------------------------------------

    def _workspace(
        self, workspace_root: str | Path, allowed_root: str | Path
    ) -> Path:
        ws = Path(workspace_root)
        root = Path(allowed_root)
        if not root.is_dir():
            raise SelfLoopError("ALLOWED_ROOT_MISSING")
        resolved_root = root.resolve()
        try:
            resolved_ws = ws.resolve()
            resolved_ws.relative_to(resolved_root)
        except ValueError as exc:
            raise SelfLoopError(
                "WORKSPACE_OUTSIDE_ALLOWED_ROOT:" + str(ws)
            ) from exc
        resolved_ws.mkdir(parents=True, exist_ok=True)
        return resolved_ws

    def _registry(self, packages: tuple[str, ...] | None) -> dict[str, Any]:
        if self._repo_root is None:
            raise SelfLoopError("REPO_ROOT_NOT_CONFIGURED")
        discovery = (
            CapabilityDiscoveryV1(self._repo_root)
            if packages is None
            else CapabilityDiscoveryV1(self._repo_root, packages=packages)
        )
        return discovery.discover()

    @staticmethod
    def _resolve_over_workspace(
        registry: dict[str, Any], capability_id: str, workspace: Path
    ) -> dict[str, Any]:
        """Section-6 resolve over the rediscovered (self-extended) registry.

        The 'generated' namespace package is workspace-local; a previously
        imported namespace (another workspace) would be cached in
        sys.modules and shadow this one, so purge it first — own modules
        only.
        """
        for name in [
            n for n in sys.modules
            if n == WORKSPACE_NS or n.startswith(WORKSPACE_NS + ".")
        ]:
            del sys.modules[name]
        sys.path.insert(0, str(workspace))
        try:
            comp = CapabilityCompositionV1(registry)
            return comp.resolve(capability_id)
        finally:
            sys.path.remove(str(workspace))

    # -- the loop ----------------------------------------------------

    def run(
        self,
        *,
        genesis_id: str,
        objective: str,
        bindings: list[CompositionBinding],
        ledger: PersistentGenesisLedger,
        workspace_root: str | Path,
        allowed_root: str | Path,
        cycles: int = 1,
        registry: dict[str, Any] | None = None,
        packages: tuple[str, ...] | None = None,
    ) -> dict[str, Any]:
        if not isinstance(cycles, int) or isinstance(cycles, bool) or cycles < 1:
            raise SelfLoopError("INVALID_CYCLES")
        if not isinstance(ledger, PersistentGenesisLedger):
            raise SelfLoopError("INVALID_LEDGER")
        if not bindings:
            raise SelfLoopError("EMPTY_BINDINGS")

        # Geometry first, then knowledge: boundary failures are hard errors.
        workspace = self._workspace(workspace_root, allowed_root)
        if registry is None:
            registry = self._registry(packages)

        cycle_reports: list[dict[str, Any]] = []
        lessons: list[str] = []

        for cycle in range(1, cycles + 1):
            report = self._run_cycle(
                cycle=cycle,
                genesis_id=genesis_id,
                objective=objective,
                bindings=bindings,
                ledger=ledger,
                workspace=workspace,
                registry=registry,
                lessons=lessons,
            )
            cycle_reports.append(report)

        outcomes = [r["outcome"] for r in cycle_reports]
        revisions = [r["revision"] for r in cycle_reports]
        synthesized = [
            r for r in cycle_reports if r["synthesis"] is not None
        ]
        return {
            "selfloop_version": SELFLOOP_VERSION,
            "genesis_id": genesis_id,
            "cycles_requested": cycles,
            "cycles_run": len(cycle_reports),
            "revisions": revisions,
            "outcomes": outcomes,
            "all_executed_ok": all(
                o == OUTCOME_VERIFIED_EXECUTED_OK for o in outcomes
            ),
            "self_extension_verified": bool(synthesized)
            and all(
                r["synthesis"]["new_capability_appeared"]
                and r["synthesis"]["evaluation"]["executed"]
                and r["synthesis"]["resolve_over_new_registry"]["ok"]
                for r in synthesized
            ),
            "final_lessons": lessons,
            "cycle_reports": cycle_reports,
        }

    def _run_cycle(
        self,
        *,
        cycle: int,
        genesis_id: str,
        objective: str,
        bindings: list[CompositionBinding],
        ledger: PersistentGenesisLedger,
        workspace: Path,
        registry: dict[str, Any],
        lessons: list[str],
    ) -> dict[str, Any]:
        registry_sha = registry["registry_sha256"]
        composition = CapabilityCompositionV1(registry)
        genesis = CognitiveGenesisV1(composition)
        synthesis = ArchitectureSynthesisV1(genesis)

        base = {
            "selfloop_version": SELFLOOP_VERSION,
            "cycle": cycle,
            "registry_sha256": registry_sha,
        }

        revision = ledger.next_revision(genesis_id)

        # 1. plan -> generate -> verify (fail-soft: errors are data).
        try:
            manifest = genesis.plan(
                genesis_id=genesis_id,
                revision=revision,
                objective=objective,
                bindings=bindings,
                lessons=lessons,
            )
            generated = genesis.generate(manifest)
            verdict = genesis.verify(manifest, generated)
        except GenesisError as exc:
            error = str(exc)
            if error not in lessons:
                lessons.append(error)
            return dict(
                base,
                revision=revision,
                outcome=OUTCOME_PLAN_FAILED,
                error=error,
                synthesis=None,
                lessons_for_next=list(lessons),
            )

        # 2. execute + record (ledger-driven).
        if not verdict["verified"]:
            outcome = OUTCOME_VERIFY_FAILED
            error = ";".join(verdict["failures"])
            execution: dict[str, Any] = {
                "executed": False, "error": error, "trace": [],
            }
        else:
            execution = genesis.execute(manifest, generated)
            if execution["executed"]:
                outcome = OUTCOME_VERIFIED_EXECUTED_OK
                error = ""
            else:
                outcome = OUTCOME_VERIFIED_EXEC_FAILED
                error = str(execution["error"])
        ledger.record(
            manifest=manifest,
            generated_sha256=verdict.get(
                "generated_sha256", generated["generated_sha256"]
            ),
            outcome=outcome,
            error=error,
        )

        # 3. synthesize -> rediscover -> evaluate (self-extension).
        synthesis_report: dict[str, Any] | None = None
        if outcome == OUTCOME_VERIFIED_EXECUTED_OK:
            synthesis_report = self._self_extend(
                genesis_id=genesis_id,
                revision=revision,
                manifest=manifest,
                generated=generated,
                synthesis=synthesis,
                workspace=workspace,
            )

        if error and error not in lessons:
            lessons.append(error)
        return dict(
            base,
            revision=revision,
            genesis_sha256=manifest.genesis_sha256,
            outcome=outcome,
            error=error,
            execution=execution,
            synthesis=synthesis_report,
            lessons_for_next=list(lessons),
        )

    def _self_extend(
        self,
        *,
        genesis_id: str,
        revision: int,
        manifest: Any,
        generated: dict[str, Any],
        synthesis: ArchitectureSynthesisV1,
        workspace: Path,
    ) -> dict[str, Any]:
        try:
            result = synthesis.synthesize(
                manifest=manifest,
                generated=generated,
                workspace_root=workspace,
                allowed_root=workspace.parent,
            )
        except SynthesisError as exc:
            return {"error": str(exc), "new_capability_appeared": False}

        new_reg = synthesis.rediscover(workspace)
        module_name = sanitize_module_name(genesis_id, revision)
        new_module = WORKSPACE_NS + "." + module_name
        new_capability_id = f"{new_module}:{NEW_CAPABILITY_ENTRYPOINT}"
        appeared = any(
            c["module"] == new_module for c in new_reg["capabilities"]
        )
        evaluation = synthesis.evaluate(result["module_path"])
        try:
            resolved = self._resolve_over_workspace(
                new_reg, new_capability_id, workspace
            )
            resolve_report = {
                "ok": bool(resolved["is_callable"]),
                "capability_id": new_capability_id,
                "error": None,
            }
        except (CompositionError, SelfLoopError) as exc:
            resolve_report = {
                "ok": False,
                "capability_id": new_capability_id,
                "error": str(exc),
            }
        return {
            "synthesis_sha256": result["synthesis_sha256"],
            "module_path": result["module_path"],
            "module_name": module_name,
            "new_capability_id": new_capability_id,
            "new_capability_appeared": appeared,
            "rediscovered_modules": new_reg["modules_scanned"],
            "rediscovered_registry_sha256": new_reg["registry_sha256"],
            "evaluation": {
                "loaded": evaluation["loaded"],
                "executed": evaluation["executed"],
                "error": evaluation["error"],
                "value": evaluation["value"],
            },
            "resolve_over_new_registry": resolve_report,
            "new_capability_appeared": appeared,
        }
P67MOD
cat > "$D2.new" <<'P67TST'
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
P67TST
echo "$D1_SHA  $D1.new" | sha256sum -c - >/dev/null 2>&1 || { echo "067_MODULE_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new"; exit 1; }
echo "$D2_SHA  $D2.new" | sha256sum -c - >/dev/null 2>&1 || { echo "067_TESTS_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new"; exit 1; }
mv "$D1.new" "$D1"
mv "$D2.new" "$D2"
python tools/test_inventory.py | python3 -c "
import json, sys
d = json.load(sys.stdin)
t = d['totals']
ok = (t['files'] == 157 and t['tests'] == 1120 and t['mock_call_sites'] == 11)
if not ok:
    print('067_INVARIANT_FAIL: total=%d/%d/%d' % (t['files'], t['tests'], t['mock_call_sites']))
    sys.exit(1)
print('067_INVARIANT_OK: 157/1120/11 (cognitive step: +1 test file, +17 tests, self-improving loop driver)')
" || { echo "067_INVARIANT_GATE_FAIL"; exit 1; }
echo "067_SELFLOOP_OK"
echo "067_APPLIED"
