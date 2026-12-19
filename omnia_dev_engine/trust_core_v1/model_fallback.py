"""GovernedProviderFallbackChain: bounded, governed retries across an
ordered provider chain (L1 of the OMNIA target architecture).

Every attempt delegates to an injected governed gateway ``complete`` call,
so each attempt keeps its own signed receipt on the governed ledger.  The
chain never fabricates success: it returns "EXECUTED" only when some attempt
returned "EXECUTED", and it fails closed ("ALL_PROVIDERS_FAILED") when every
provider is exhausted.

Retry policy (fail-safe defaults):
- RETRYABLE: status EXECUTION_FAILED whose error_note carries a transient
  marker (429, 500, 502, 503, 504, RATE_LIMIT, TIMEOUT).
- NON-RETRYABLE (fail fast to next provider): everything else, including
  BLOCKED_BY_GATE and key/endpoint configuration errors.
- A provider is abandoned after max_attempts_per_provider attempts.
- Backoff before retry N is backoff_seconds * (N - 1), via an injectable
  sleep_fn (no real sleeping in tests).
"""
from __future__ import annotations

import time
from typing import Any, Callable
from uuid import uuid4

RETRYABLE_MARKERS: tuple[str, ...] = (
    "429", "500", "502", "503", "504", "RATE_LIMIT", "TIMEOUT",
)

COMPLETE_FN = Callable[..., dict[str, Any]]


def is_retryable(status: str, error_note: str) -> bool:
    if status != "EXECUTION_FAILED":
        return False
    note = (error_note or "").upper()
    return any(marker in note for marker in RETRYABLE_MARKERS)


class GovernedProviderFallbackChain:
    def __init__(
        self,
        gateway: COMPLETE_FN,
        provider_ids: tuple[str, ...] | list[str],
        *,
        max_attempts_per_provider: int = 2,
        backoff_seconds: float = 1.0,
        sleep_fn: Callable[[float], None] = time.sleep,
        execution_id_prefix: str = "chain",
    ) -> None:
        if callable(gateway):
            self._complete = gateway
        elif hasattr(gateway, "complete") and callable(gateway.complete):
            self._complete = gateway.complete
        else:
            raise ValueError("GATEWAY_MUST_PROVIDE_COMPLETE")
        ids = tuple(str(p) for p in provider_ids)
        if not ids or any(not p.strip() for p in ids):
            raise ValueError("PROVIDER_IDS_REQUIRED")
        if int(max_attempts_per_provider) < 1:
            raise ValueError("MAX_ATTEMPTS_MUST_BE_POSITIVE")
        if float(backoff_seconds) < 0:
            raise ValueError("BACKOFF_MUST_BE_NON_NEGATIVE")
        self._provider_ids = ids
        self._max_attempts = int(max_attempts_per_provider)
        self._backoff = float(backoff_seconds)
        self._sleep = sleep_fn
        self._prefix = str(execution_id_prefix)

    def complete(self, *, subject_id: str, prompt: str) -> dict[str, Any]:
        attempts: list[dict[str, Any]] = []
        for provider_id in self._provider_ids:
            for attempt in range(1, self._max_attempts + 1):
                result = self._complete(
                    execution_id=(
                        f"{self._prefix}-{provider_id}-{attempt}-{uuid4().hex[:8]}"
                    ),
                    subject_id=subject_id,
                    provider_id=provider_id,
                    prompt=prompt,
                )
                if not isinstance(result, dict):
                    raise ValueError("GATEWAY_RESULT_MUST_BE_DICT")
                status = str(result.get("status") or "")
                note = str(result.get("error_note") or "")
                attempts.append({
                    "provider_id": provider_id,
                    "attempt": attempt,
                    "status": status,
                    "error_note": note,
                })
                if status == "EXECUTED":
                    return {
                        "status": "EXECUTED",
                        "provider_id": provider_id,
                        "attempt": attempt,
                        "output": result.get("output"),
                        "output_digest": result.get("output_digest"),
                        "receipt": result.get("receipt"),
                        "attempts": attempts,
                    }
                if not is_retryable(status, note):
                    break
                if attempt < self._max_attempts:
                    self._sleep(self._backoff * attempt)
        return {"status": "ALL_PROVIDERS_FAILED", "attempts": attempts}
