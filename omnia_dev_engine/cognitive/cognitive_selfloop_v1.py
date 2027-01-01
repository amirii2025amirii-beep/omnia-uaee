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
