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


def sanitize_snippet(raw: object, limit: int = 200) -> str:
    import json as _json
    import re as _re
    try:
        text = _json.dumps(raw, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        text = str(raw)
    text = _re.sub(r"(Bearer\s+)\S+", r"\1[REDACTED]", text, flags=_re.IGNORECASE)
    text = _re.sub(r"(?i)(api[_-]?key\"?\s*[:=]\s*\"?)[^\"\s,}]+", r"\1[REDACTED]", text)
    text = text.replace("\n", " ").replace("\r", " ")
    if len(text) > limit:
        text = text[:limit] + "..."
    return text


def unwrap_http_envelope(raw: object) -> object:
    import json as _json
    if not isinstance(raw, dict) or "status_code" not in raw or "body" not in raw:
        return raw
    status = raw.get("status_code")
    body = raw.get("body")
    if not isinstance(status, int) or isinstance(status, bool):
        raise ValueError("HTTP_ENVELOPE_BAD_STATUS")
    if not 200 <= status < 300:
        raise ValueError(f"HTTP_NON_2XX:{status}")
    if not isinstance(body, str):
        raise ValueError("HTTP_ENVELOPE_BAD_BODY")
    try:
        return _json.loads(body)
    except _json.JSONDecodeError as exc:
        raise ValueError("HTTP_BODY_NOT_JSON") from exc
