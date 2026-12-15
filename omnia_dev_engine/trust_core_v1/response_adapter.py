from __future__ import annotations

from typing import Any


def extract_openai_text(raw: Any) -> str:
    if not isinstance(raw, dict):
        raise ValueError("RESPONSE_NOT_OBJECT")
    choices = raw.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ValueError("RESPONSE_NO_CHOICES")
    first = choices[0]
    if not isinstance(first, dict):
        raise ValueError("RESPONSE_CHOICE_NOT_OBJECT")
    message = first.get("message")
    if isinstance(message, dict) and isinstance(message.get("content"), str):
        return message["content"]
    if isinstance(first.get("text"), str):
        return first["text"]
    raise ValueError("RESPONSE_TEXT_FIELD_MISSING")


def normalize_http_output(raw: Any) -> dict[str, Any]:
    return {"text": extract_openai_text(raw), "raw": raw}
