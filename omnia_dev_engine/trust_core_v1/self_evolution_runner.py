"""Phase 83 (part 2): SelfEvolutionRunner — wires the cycle to real components.

Connects the Phase 83 (part 1) SelfEvolutionCycle stage machine to the
rest of OMNIA's governed machinery:

- DISCOVER/PROPOSE/GOVERNED_PLAN/EVALUATE/POST_DEPLOYMENT_AUDIT are
  injected callables; each JSON-able artifact is canonical-digested and
  the digest is bound into the signed transition receipt.
- EXECUTE REQUIRES a handler — the canonical wiring calls a
  GovernanceProxy (single-writer governed runtime) so every real action
  carries its own signed execution receipt.  The governed receipt digest
  becomes the stage artifact.
- ATTEST prefers a real IndependentAttestator (L9, out-of-band): the
  attestation report is the stage artifact and `attested == False`
  fails the stage.  The no-self-attestation rule is enforced by the
  cycle itself (attestor actor != proposer/executor actors).
- POST_DEPLOYMENT_AUDIT receives the ATTESTATION REPORT (not the
  executor's own claim) as its input artifact.
- Fail-closed: any stage exception, missing required handler, failed
  attestation, denied approval, or invalid validation HALTS the cycle
  via a FAIL transition; a halted cycle reports HALTED and accepts no
  further transitions.
"""
from __future__ import annotations

from typing import Any, Callable

from omnia_dev_engine.trust_core_v1.self_evolution import (
    STAGES,
    SelfEvolutionCycle,
    SelfEvolutionError,
)
from omnia_dev_engine.trust_core_v1.universal_data_model import canonical_digest

DEFAULT_ACTORS = {
    "DISCOVER": "omnia-discoverer",
    "PROPOSE": "omnia-proposer",
    "GOVERNED_PLAN": "omnia-planner",
    "EXECUTE": "omnia-executor",
    "EVALUATE": "omnia-evaluator",
    "ATTEST": "omnia-attestator",
    "POST_DEPLOYMENT_AUDIT": "omnia-auditor",
}

_START_DIGEST = canonical_digest({"cycle_start": True})


class SelfEvolutionRunner:
    """Drives one SelfEvolutionCycle end-to-end.  Fail-closed by design."""

    def __init__(self, *, cycle: SelfEvolutionCycle,
                 actors: dict[str, str] | None = None,
                 handlers: dict[str, Callable[[dict], dict]] | None = None,
                 attestator: Any = None,
                 approval_ref: str = "") -> None:
        if not isinstance(cycle, SelfEvolutionCycle):
            raise ValueError("cycle must be a SelfEvolutionCycle")
        actors = dict(actors or {})
        handlers = dict(handlers or {})
        for name, mapping in (("actors", actors), ("handlers", handlers)):
            unknown = set(mapping) - set(STAGES)
            if unknown:
                raise ValueError(f"unknown stage in {name}: {sorted(unknown)}")
        for stage, handler in handlers.items():
            if not callable(handler):
                raise ValueError(f"handler for {stage} must be callable")
        if attestator is not None and not hasattr(attestator, "attest"):
            raise ValueError("attestator must provide attest()")
        self._cycle = cycle
        self._actors = {**DEFAULT_ACTORS, **actors}
        self._handlers = handlers
        self._attestator = attestator
        self._approval_ref = str(approval_ref)

    def run(self) -> dict[str, Any]:
        results: dict[str, Any] = {}
        prev_artifact: dict[str, Any] = {}
        prev_digest = _START_DIGEST
        for stage in STAGES:
            try:
                if stage == "EXECUTE":
                    # Phase 88 fix: the human approval gate is pre-flighted
                    # BEFORE the handler runs.  The handler must run first
                    # (its artifact digest is bound into the transition),
                    # so without this pre-flight a DENIED approval could
                    # never un-execute a real effect (verified: the old
                    # order produced a governed receipt despite denial).
                    self._cycle.ensure_approved(
                        actor_id=self._actors[stage],
                        approval_ref=self._approval_ref)
                artifact = self._run_stage(stage, prev_artifact)
            except SelfEvolutionError as exc:
                # cycle already recorded the signed FAIL receipt
                return self._fail(stage, results, str(exc), halt=False)
            except BaseException as exc:
                return self._fail(stage, results,
                                  f"STAGE_ERROR:{type(exc).__name__}:{exc}")
            dig = canonical_digest(artifact)
            try:
                self._cycle.transition(
                    actor_id=self._actors[stage], input_digest=prev_digest,
                    output_digest=dig, validation="PASS",
                    approval_ref=self._approval_ref if stage == "EXECUTE" else "")
            except SelfEvolutionError as exc:
                return self._fail(stage, results, str(exc), halt=False)
            results[stage] = {"output_digest": dig, "artifact": artifact}
            prev_artifact, prev_digest = artifact, dig
        return self._finish(results)

    def _run_stage(self, stage: str, prev_artifact: dict) -> dict[str, Any]:
        handler = self._handlers.get(stage)
        if stage == "EXECUTE":
            if handler is None:
                raise RuntimeError("EXECUTE_STAGE_HANDLER_REQUIRED")
            return handler(prev_artifact)
        if stage == "ATTEST":
            if self._attestator is not None:
                report = self._attestator.attest()
                if not isinstance(report, dict) or not report.get("attested"):
                    raise RuntimeError("ATTESTATION_FAILED")
                return report
            if handler is None:
                raise RuntimeError("ATTEST_STAGE_HANDLER_REQUIRED")
            return handler(prev_artifact)
        return handler(prev_artifact) if handler else {"skipped": True}

    def _fail(self, stage: str, results: dict, reason: str,
              halt: bool = True) -> dict[str, Any]:
        if halt:
            try:  # formally halt the cycle with a FAIL transition
                self._cycle.transition(
                    actor_id="omnia-runner", input_digest=reason,
                    output_digest=reason, validation=f"FAIL:{reason}")
            except SelfEvolutionError:
                pass  # already halted — that is fine, still fail-closed
        return self._finish(results, failed_stage=stage, fail_reason=reason)

    def _finish(self, results: dict, failed_stage: str | None = None,
                fail_reason: str | None = None) -> dict[str, Any]:
        st = self._cycle.status()
        halted = st["halted"] or fail_reason is not None
        return {
            "status": "HALTED" if halted else "COMPLETED",
            "failed_stage": failed_stage,
            "fail_reason": fail_reason,
            "halted": st["halted"],
            "halt_reason": st["halt_reason"],
            "completed": st["completed"],
            "stage_results": results,
            "transition_count": st["transition_count"],
        }
