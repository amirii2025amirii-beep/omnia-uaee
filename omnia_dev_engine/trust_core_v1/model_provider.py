from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

ALLOWED_PROVIDER_KINDS: tuple[str, ...] = ("HTTP_JSON", "SIMULATED")
DEFAULT_TIMEOUT_SECONDS = 30
MAX_RESPONSE_BYTES = 131072


@dataclass(frozen=True)
class ProviderDescriptor:
    provider_id: str
    kind: str
    model: str
    endpoint: str
    scope: str = "model:invoke"
    risk_level: str = "LOW"
    enabled: bool = False
    api_key_env: str = ""

    def __post_init__(self) -> None:
        if not self.provider_id.strip():
            raise ValueError("provider_id required")
        if self.kind not in ALLOWED_PROVIDER_KINDS:
            raise ValueError(f"Unsupported provider kind: {self.kind}")
        if not self.model.strip():
            raise ValueError("model required")
        parsed = urlparse(self.endpoint)
        if self.kind == "HTTP_JSON":
            if parsed.scheme != "https" or not parsed.hostname:
                raise ValueError("HTTP_JSON endpoint must be https URL")


class ProviderRegistry:
    def __init__(self) -> None:
        self._providers: dict[str, ProviderDescriptor] = {}

    def register(self, descriptor: ProviderDescriptor) -> ProviderDescriptor:
        if descriptor.provider_id in self._providers:
            raise ValueError(f"Duplicate provider_id: {descriptor.provider_id}")
        self._providers[descriptor.provider_id] = descriptor
        return descriptor

    def get(self, provider_id: str) -> ProviderDescriptor:
        if provider_id not in self._providers:
            raise KeyError(f"Unknown provider_id: {provider_id}")
        return self._providers[provider_id]

    def list(self) -> tuple[ProviderDescriptor, ...]:
        return tuple(self._providers.values())


class HTTPJsonExecutor:
    """Governed HTTP executor: https-only, host allowlist, key from env, capped output."""

    def __init__(
        self,
        *,
        allowed_hosts: tuple[str, ...],
        timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
        max_response_bytes: int = MAX_RESPONSE_BYTES,
    ) -> None:
        self._allowed = {h.strip().lower() for h in allowed_hosts if h.strip()}
        self._timeout = int(timeout_seconds)
        self._max = int(max_response_bytes)

    def add_allowed_host(self, host: str) -> None:
        cleaned = (host or "").strip().lower()
        if not cleaned:
            raise ValueError("HOST_REQUIRED")
        self._allowed.add(cleaned)

    def __call__(self, arguments: dict[str, Any]) -> dict[str, Any]:
        url = str(arguments.get("url") or "")
        payload = arguments.get("payload")
        header_env = str(arguments.get("api_key_env") or "")
        if not isinstance(payload, dict):
            raise ValueError("PAYLOAD_MUST_BE_OBJECT")
        parsed = urlparse(url)
        if parsed.scheme != "https":
            raise ValueError("HTTPS_REQUIRED")
        host = (parsed.hostname or "").lower()
        if host not in self._allowed:
            raise ValueError(f"HOST_NOT_ALLOWED:{host}")
        if not header_env:
            raise ValueError("API_KEY_ENV_REQUIRED")
        api_key = os.environ.get(header_env, "")
        if not api_key.strip():
            raise ValueError(f"API_KEY_MISSING:{header_env}")
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                raw = resp.read(self._max + 1)
                return {
                    "status_code": resp.status,
                    "body": raw[: self._max].decode("utf-8", errors="replace"),
                    "truncated": len(raw) > self._max,
                }
        except urllib.error.HTTPError as exc:
            return {"status_code": exc.code, "body": exc.read(self._max).decode("utf-8", errors="replace")}
        except urllib.error.URLError as exc:
            raise ValueError(f"HTTP_URL_ERROR:{exc.reason}") from exc


class SimulatedProviderHandler:
    """Offline provider used to prove the governed model-call loop end to end."""

    def __init__(self, model: str = "simulated-v1") -> None:
        self._model = model

    def __call__(self, arguments: dict[str, Any]) -> dict[str, Any]:
        prompt = arguments.get("prompt")
        return {
            "provider": "simulated",
            "model": self._model,
            "prompt_chars": len(prompt) if isinstance(prompt, str) else 0,
            "text": f"[{self._model}] simulated completion",
        }
