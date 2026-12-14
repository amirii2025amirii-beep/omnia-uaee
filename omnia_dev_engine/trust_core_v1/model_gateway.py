from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

from omnia_dev_engine.trust_core_v1.model_provider import (
    HTTPJsonExecutor,
    ProviderDescriptor,
    ProviderRegistry,
    SimulatedProviderHandler,
)
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime


@dataclass
class GovernedModelGateway:
    """Single facade for model calls: every invocation is a governed, signed, replay-protected execution."""

    runtime: GovernedRuntime
    registry: ProviderRegistry = field(default_factory=ProviderRegistry)
    _http: HTTPJsonExecutor = field(default_factory=lambda: HTTPJsonExecutor(allowed_hosts=()))
    _simulated: SimulatedProviderHandler = field(default_factory=SimulatedProviderHandler)
    _current: ProviderDescriptor | None = None
    _last_output: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        self.runtime.register_executor("HTTP", self._dispatch)
        self.runtime.register_executor("SIMULATED", self._dispatch)

    def register_provider(self, descriptor: ProviderDescriptor, *, allow: bool = False) -> ProviderDescriptor:
        self.registry.register(descriptor)
        if descriptor.kind == "HTTP_JSON":
            host = (urlparse(descriptor.endpoint).hostname or "").strip().lower()
            self._http.add_allowed_host(host)
        if allow:
            self.runtime.add_rule(PolicyRule(
                rule_id=f"ALLOW-MODEL-{descriptor.provider_id}",
                action_type=f"MODEL:{descriptor.provider_id}",
                risk_level=descriptor.risk_level,
                verdict="ALLOW",
                allowed_scopes=(),
                description=f"allow provider {descriptor.provider_id}",
            ))
        return descriptor

    def _dispatch(self, arguments: dict[str, Any]) -> dict[str, Any]:
        if self._current is None:
            raise ValueError("NO_ACTIVE_PROVIDER_DISPATCH")
        if self._current.kind == "SIMULATED":
            output = self._simulated(arguments)
        else:
            output = self._http(arguments)
        self._last_output = output
        return output

    def complete(
        self,
        *,
        execution_id: str,
        subject_id: str,
        provider_id: str,
        prompt: str,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        descriptor = self.registry.get(provider_id)
        if descriptor.kind == "HTTP_JSON":
            if not descriptor.endpoint:
                raise ValueError("ENDPOINT_REQUIRED")
            api_key_env = (descriptor.api_key_env or "").strip()
            if not api_key_env:
                raise ValueError(f"API_KEY_ENV_REQUIRED_FOR:{provider_id}")
            payload = {
                "model": descriptor.model,
                "messages": [{"role": "user", "content": prompt}],
            }
            if params:
                payload.update(params)
            arguments: dict[str, Any] = {
                "url": descriptor.endpoint,
                "payload": payload,
                "api_key_env": api_key_env,
            }
            executor_kind = "HTTP"
        else:
            arguments = {"prompt": prompt}
            executor_kind = "SIMULATED"

        self._current = descriptor
        self._last_output = None
        try:
            rec = self.runtime.execute(
                execution_id=execution_id,
                subject_id=subject_id,
                action_type=f"MODEL:{provider_id}",
                scope=descriptor.scope,
                risk_level=descriptor.risk_level,
                executor_kind=executor_kind,
                arguments=arguments,
            )
        finally:
            self._current = None
        return {
            "status": rec.status,
            "output": self._last_output if rec.status == "EXECUTED" else None,
            "output_digest": rec.output_digest,
            "error_note": rec.error_note,
            "receipt": rec,
        }
