from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

DEFAULT_ALLOWED_BINARIES: tuple[str, ...] = (
    "ls", "cat", "head", "tail", "wc", "grep", "find", "date", "uname", "df",
)


class LocalCommandExecutor:
    """Sandboxed LOCAL_CMD handler: allowlisted binaries, argv list, no shell, timeout, output cap."""

    def __init__(
        self,
        *,
        allowed_binaries: tuple[str, ...] = DEFAULT_ALLOWED_BINARIES,
        working_dir: str | Path = ".",
        timeout_seconds: int = 10,
        max_output_bytes: int = 65536,
    ) -> None:
        self._allowed = {b.strip() for b in allowed_binaries if b.strip()}
        self._working_dir = Path(working_dir).resolve()
        self._timeout = int(timeout_seconds)
        self._max_output = int(max_output_bytes)

    def _resolve_binary(self, name: str) -> str:
        base = Path(name).name
        if base not in self._allowed:
            raise ValueError(f"BINARY_NOT_ALLOWED:{base}")
        resolved = shutil.which(base)
        if not resolved:
            raise ValueError(f"BINARY_NOT_FOUND:{base}")
        return resolved

    def __call__(self, arguments: dict[str, Any]) -> dict[str, Any]:
        argv = arguments.get("argv")
        if not isinstance(argv, list) or not argv or not all(isinstance(a, str) for a in argv):
            raise ValueError("ARGV_MUST_BE_NON_EMPTY_STRING_LIST")
        resolved_argv = [self._resolve_binary(argv[0])] + argv[1:]
        proc = subprocess.run(
            resolved_argv,
            cwd=str(self._working_dir),
            timeout=self._timeout,
            capture_output=True,
            text=True,
            shell=False,
        )
        return {
            "exit_code": proc.returncode,
            "stdout": proc.stdout[: self._max_output],
            "stderr": proc.stderr[: self._max_output],
            "stdout_truncated": len(proc.stdout) > self._max_output,
            "stderr_truncated": len(proc.stderr) > self._max_output,
        }
