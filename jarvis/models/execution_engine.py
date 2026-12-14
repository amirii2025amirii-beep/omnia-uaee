from dataclasses import dataclass
from typing import Optional

from jarvis.models.intelligence_router import (
    IntelligenceRouter,
    RouteDecision,
)


@dataclass(frozen=True)
class ExecutionResult:
    decision: RouteDecision
    status: str
    text: Optional[str]
    mocked: Optional[bool]
    error_type: Optional[str] = None
    error: Optional[str] = None


class ExecutionEngine:
    """
    OMNIA Model Execution Engine.

    - Uses the existing IntelligenceRouter.
    - Executes through the configured ModelGateway.
    - Defaults to offline mock execution.
    - Requires explicit permission for live providers.
    - Does not pretend that a quantum backend exists.
    """

    def __init__(self, router=None):
        self.router = router or IntelligenceRouter()

    def execute(
        self,
        messages,
        task_type="general",
        provider="mock",
        model=None,
        allow_live=False,
        **limits
    ):
        if task_type == "quantum":
            raise NotImplementedError(
                "QUANTUM_BACKEND_NOT_CONNECTED"
            )

        decision = self.router.route(
            task_type=task_type,
            provider=provider,
            model=model,
            allow_live=allow_live,
        )

        try:
            response = self.router.gateway.complete(
                messages=messages,
                provider=decision.provider,
                model=decision.model,
                **limits
            )

            return ExecutionResult(
                decision=decision,
                status="SUCCESS",
                text=response.text,
                mocked=response.mocked,
            )

        except Exception as exc:
            return ExecutionResult(
                decision=decision,
                status="FAILED",
                text=None,
                mocked=None,
                error_type=type(exc).__name__,
                error=str(exc),
            )
