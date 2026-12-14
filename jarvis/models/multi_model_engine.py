from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Optional

from jarvis.models.execution_engine import ExecutionEngine


@dataclass(frozen=True)
class ModelRun:
    provider: str
    model: Optional[str]
    status: str
    text: Optional[str]
    mocked: Optional[bool]
    error_type: Optional[str] = None
    error: Optional[str] = None


@dataclass(frozen=True)
class MultiModelResult:
    status: str
    runs: tuple
    successful: int
    failed: int
    agreement: str


class MultiModelEngine:
    """
    OMNIA Multi-Model Intelligence Engine.

    Bounded concurrent execution.
    Explicit provider permissions.
    No automatic paid calls.
    Exact-text agreement only; no fabricated consensus.
    """

    MAX_MODELS = 3

    def __init__(self, execution_engine=None):
        self.engine = execution_engine or ExecutionEngine()

    def _run_one(self, messages, task_type, target):
        provider = target["provider"]
        model = target.get("model")
        allow_live = target.get("allow_live", False)

        try:
            result = self.engine.execute(
                messages=messages,
                task_type=task_type,
                provider=provider,
                model=model,
                allow_live=allow_live,
            )

            return ModelRun(
                provider=provider,
                model=model or result.decision.model,
                status=result.status,
                text=result.text,
                mocked=result.mocked,
                error_type=result.error_type,
                error=result.error,
            )

        except Exception as exc:
            return ModelRun(
                provider=provider,
                model=model,
                status="REJECTED",
                text=None,
                mocked=None,
                error_type=type(exc).__name__,
                error=str(exc),
            )

    def execute(
        self,
        messages,
        targets,
        task_type="general",
    ):
        if not isinstance(targets, list) or not targets:
            raise ValueError("TARGETS_MUST_BE_NONEMPTY_LIST")

        if len(targets) > self.MAX_MODELS:
            raise ValueError("MAX_MODEL_LIMIT_EXCEEDED")

        if task_type == "quantum":
            raise NotImplementedError(
                "QUANTUM_BACKEND_NOT_CONNECTED"
            )

        for target in targets:
            if not isinstance(target, dict):
                raise ValueError("EACH_TARGET_MUST_BE_A_DICTIONARY")

            if set(target) - {"provider", "model", "allow_live"}:
                raise ValueError("UNSUPPORTED_TARGET_FIELD")

            if not isinstance(target.get("provider"), str):
                raise ValueError("PROVIDER_REQUIRED")

            if "allow_live" in target and not isinstance(
                target["allow_live"], bool
            ):
                raise ValueError("ALLOW_LIVE_MUST_BE_BOOLEAN")

        with ThreadPoolExecutor(
            max_workers=min(len(targets), self.MAX_MODELS)
        ) as executor:
            runs = tuple(executor.map(
                lambda target: self._run_one(
                    messages, task_type, target
                ),
                targets
            ))

        successful_runs = [
            run for run in runs if run.status == "SUCCESS"
        ]

        successful = len(successful_runs)
        failed = len(runs) - successful

        if successful == 0:
            agreement = "NO_SUCCESSFUL_RESPONSES"
        elif successful == 1:
            agreement = "SINGLE_RESPONSE_NOT_COMPARABLE"
        else:
            normalized = {
                run.text.strip()
                for run in successful_runs
            }
            agreement = (
                "EXACT_MATCH"
                if len(normalized) == 1
                else "DIVERGENT"
            )

        status = (
            "SUCCESS"
            if failed == 0
            else "PARTIAL_SUCCESS"
            if successful > 0
            else "FAILED"
        )

        return MultiModelResult(
            status=status,
            runs=runs,
            successful=successful,
            failed=failed,
            agreement=agreement,
        )
