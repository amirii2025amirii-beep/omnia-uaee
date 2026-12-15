from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Iterable

ALLOWLIST_VERSION = 1


def validate_binary_name(name: str) -> str:
    cleaned = (name or "").strip()
    if not cleaned:
        raise ValueError("INVALID_BINARY_NAME:EMPTY")
    if cleaned != Path(cleaned).name or cleaned in (".", ".."):
        raise ValueError(f"INVALID_BINARY_NAME:PATH_COMPONENT:{cleaned}")
    if any(ch.isspace() for ch in cleaned):
        raise ValueError(f"INVALID_BINARY_NAME:WHITESPACE:{cleaned}")
    return cleaned


class CommandAllowlistStore:
    """Persists the dynamic command allowlist as atomic JSON (mirrors PolicyFileStore)."""

    def __init__(self, path: str | Path | None = None) -> None:
        self._path = Path(path) if path is not None else None

    def load(self) -> set[str]:
        if self._path is None or not self._path.exists():
            return set()
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"INVALID_ALLOWLIST_FILE:{exc}") from exc
        if not isinstance(data, dict) or data.get("version") != ALLOWLIST_VERSION:
            raise ValueError("INVALID_ALLOWLIST_FILE_STRUCTURE")
        entries = data.get("allowed_binaries", [])
        if not isinstance(entries, list):
            raise ValueError("INVALID_ALLOWLIST_FILE_STRUCTURE")
        return {validate_binary_name(e) for e in entries}

    def save(self, binaries: Iterable[str]) -> None:
        if self._path is None:
            return
        cleaned = sorted({validate_binary_name(b) for b in binaries})
        payload = {"version": ALLOWLIST_VERSION, "allowed_binaries": cleaned}
        tmp = self._path.with_suffix(self._path.suffix + ".tmp")
        tmp.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
        os.replace(tmp, self._path)
