import os
from dataclasses import dataclass


@dataclass
class ModelResponse:
    provider: str
    model: str
    text: str
    mocked: bool = True


class ProviderError(RuntimeError):
    pass


class ModelGateway:

    PROVIDERS = ("mock", "openai", "anthropic")

    def complete(
        self,
        messages,
        provider="mock",
        model=None,
        **limits
    ):
        if not isinstance(messages, list) or not messages:
            raise ValueError("messages must be a non-empty list")

        for item in messages:
            if not isinstance(item, dict):
                raise ValueError("each message must be a dictionary")
            if item.get("role") not in ("system", "user", "assistant"):
                raise ValueError("unsupported message role")
            if not isinstance(item.get("content"), str):
                raise ValueError("message content must be text")

        if provider not in self.PROVIDERS:
            raise ValueError("unsupported provider: " + str(provider))

        if provider == "mock":
            user_text = next(
                (m["content"] for m in reversed(messages)
                 if m["role"] == "user"),
                ""
            )
            return ModelResponse(
                "mock",
                model or "mock-v1",
                "درگاه آزمایشی OMNIA فعال است. درخواست: "
                + user_text[:500],
                True
            )

        if not model or not isinstance(model, str):
            raise ValueError("an explicit model name is required")

        if provider == "openai":
            return self._openai(messages, model, limits)

        if provider == "anthropic":
            return self._anthropic(messages, model, limits)

        raise ValueError("provider not implemented")

    def _openai(self, messages, model, limits):
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise ProviderError("OPENAI_API_KEY is not configured")

        try:
            from openai import OpenAI

            client = OpenAI(api_key=api_key, timeout=30.0)

            response = client.responses.create(
                model=model,
                input=messages,
                max_output_tokens=int(
                    limits.get("max_output_tokens", 1024)
                )
            )

            text = response.output_text

            if not isinstance(text, str) or not text:
                raise ProviderError("OpenAI returned empty text")

            return ModelResponse(
                "openai", model, text, False
            )

        except ProviderError:
            raise
        except Exception as exc:
            raise ProviderError(
                "OpenAI request failed: " + type(exc).__name__
            ) from None

    def _anthropic(self, messages, model, limits):
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            raise ProviderError("ANTHROPIC_API_KEY is not configured")

        system_parts = [
            m["content"] for m in messages
            if m["role"] == "system"
        ]

        conversation = [
            {"role": m["role"], "content": m["content"]}
            for m in messages
            if m["role"] in ("user", "assistant")
        ]

        if not conversation:
            raise ValueError("Anthropic requires a user or assistant message")

        try:
            from anthropic import Anthropic

            client = Anthropic(api_key=api_key, timeout=30.0)

            kwargs = {
                "model": model,
                "max_tokens": int(limits.get("max_tokens", 1024)),
                "messages": conversation
            }

            if system_parts:
                kwargs["system"] = "\n\n".join(system_parts)

            response = client.messages.create(**kwargs)

            text = "\n".join(
                block.text
                for block in response.content
                if getattr(block, "type", None) == "text"
            )

            if not text:
                raise ProviderError("Anthropic returned empty text")

            return ModelResponse(
                "anthropic", model, text, False
            )

        except ProviderError:
            raise
        except Exception as exc:
            raise ProviderError(
                "Anthropic request failed: " + type(exc).__name__
            ) from None
