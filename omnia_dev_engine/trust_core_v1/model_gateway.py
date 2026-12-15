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
from omnia_dev_engine.trust_core_v1.response_adapter import normalize_http_output, sanitize_snippet, unwrap_http_envelope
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

    def register_tool(
        self,
        *,
        tool_id: str,
        endpoint: str,
        api_key_env: str = "",
        risk_level: str = "MEDIUM",
        allow: bool = False,
    ) -> ProviderDescriptor:
        if not tool_id.strip():
            raise ValueError("TOOL_ID_REQUIRED")
        endpoint = (endpoint or "").strip()
        if not endpoint:
            raise ValueError("ENDPOINT_REQUIRED")
        if not endpoint.lower().startswith("https://"):
            raise ValueError("HTTPS_REQUIRED")
        descriptor = ProviderDescriptor(
            provider_id=f"HTTP-TOOL-{tool_id}",
            kind="HTTP_JSON",
            model=tool_id,
            endpoint=endpoint,
            api_key_env=api_key_env,
            risk_level=risk_level,
        )
        self.registry.register(descriptor)
        host = (urlparse(endpoint).hostname or "").strip().lower()
        self._http.add_allowed_host(host)
        if allow:
            self.runtime.add_rule(PolicyRule(
                rule_id=f"ALLOW-HTTP-TOOL-{tool_id}",
                action_type=f"HTTP_TOOL:{tool_id}",
                risk_level=risk_level,
                verdict="ALLOW",
                allowed_scopes=(),
                description=f"allow http tool {tool_id}",
            ))
        return descriptor

    def call_tool(
        self,
        *,
        execution_id: str,
        subject_id: str,
        tool_id: str,
        payload: dict[str, Any],
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        descriptor = self.registry.get(f"HTTP-TOOL-{tool_id}")
        if not isinstance(payload, dict):
            raise ValueError("TOOL_PAYLOAD_MUST_BE_OBJECT")
        api_key_env = (descriptor.api_key_env or "").strip()
        if not api_key_env:
            raise ValueError(f"API_KEY_ENV_REQUIRED_FOR:{descriptor.provider_id}")
        merged = dict(payload)
        if params:
            merged.update(params)
        arguments: dict[str, Any] = {
            "url": descriptor.endpoint,
            "payload": merged,
            "api_key_env": api_key_env,
        }
        self._current = descriptor
        self._last_output = None
        try:
            rec = self.runtime.execute(
                execution_id=execution_id,
                subject_id=subject_id,
                action_type=f"HTTP_TOOL:{tool_id}",
                scope="http:tool",
                risk_level=descriptor.risk_level,
                executor_kind="HTTP",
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

    def _dispatch(self, arguments: dict[str, Any]) -> dict[str, Any]:
        if self._current is None:
            raise ValueError("NO_ACTIVE_PROVIDER_DISPATCH")
        if self._current.kind == "SIMULATED":
            output = self._simulated(arguments)
        else:
            raw = self._http(arguments)
            try:
                output = normalize_http_output(unwrap_http_envelope(raw))
            except ValueError as exc:
                raise ValueError(f"{exc} | BODY:{sanitize_snippet(raw)}") from None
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
