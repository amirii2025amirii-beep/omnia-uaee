from dataclasses import dataclass
from typing import Optional

from jarvis.models.gateway import ModelGateway


@dataclass(frozen=True)
class RouteDecision:
    task_type: str
    provider: str
    model: Optional[str]
    reason: str
    runtime: str


class IntelligenceRouter:
    """
    OMNIA Universal Intelligence Router.

    Safe defaults:
    - Offline mock provider.
    - Explicit provider allowlist.
    - No automatic paid API calls.
    - No dynamic code loading.
    - No shell execution.
    """

    TASK_TYPES = {
        "research",
        "analysis",
        "coding",
        "verification",
        "reasoning",
        "general",
        "quantum",
    }

    PROVIDER_CATALOG = {
        "openai": "OpenAI",
        "anthropic": "Anthropic",
        "google": "Google Gemini",
        "mistral": "Mistral AI",
        "cohere": "Cohere",
        "deepseek": "DeepSeek",
        "xai": "xAI",
        "groq": "Groq",
        "openrouter": "OpenRouter",
        "ollama": "Local Ollama",
        "mock": "Local Mock Runtime",
    }

    def __init__(self, gateway=None):
        self.gateway = gateway or ModelGateway()
        self.enabled_providers = set(self.gateway.PROVIDERS)

    def catalog(self):
        return {
            name: {
                "display_name": display,
                "implemented": name in self.enabled_providers,
                "status": (
                    "AVAILABLE_ADAPTER"
                    if name in self.enabled_providers
                    else "NOT_IMPLEMENTED"
                ),
            }
            for name, display in self.PROVIDER_CATALOG.items()
        }

    def route(
        self,
        task_type="general",
        provider="mock",
        model=None,
        allow_live=False,
    ):
        if task_type not in self.TASK_TYPES:
            raise ValueError("UNSUPPORTED_TASK_TYPE")

        if provider not in self.PROVIDER_CATALOG:
            raise ValueError("UNKNOWN_PROVIDER")

        if provider not in self.enabled_providers:
            raise ValueError("PROVIDER_ADAPTER_NOT_IMPLEMENTED")

        if provider != "mock" and not allow_live:
            raise PermissionError("LIVE_PROVIDER_REQUIRES_EXPLICIT_PERMISSION")

        if provider != "mock" and not model:
            raise ValueError("EXPLICIT_MODEL_REQUIRED")

        if task_type == "quantum":
            reason = (
                "Quantum task requested; a real quantum backend "
                "must be separately connected and verified."
            )
            runtime = "QUANTUM_BACKEND_NOT_CONNECTED"
        else:
            reason = "Selected through explicit provider policy."
            runtime = (
                "LOCAL_DETERMINISTIC"
                if provider == "mock"
                else "LIVE_PROVIDER_REQUEST_ALLOWED"
            )

        return RouteDecision(
            task_type=task_type,
            provider=provider,
            model=model,
            reason=reason,
            runtime=runtime,
        )
