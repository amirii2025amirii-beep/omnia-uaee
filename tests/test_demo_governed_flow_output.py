from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


def _is_sha256_hex(value: object) -> bool:
    if not isinstance(value, str) or len(value) != 64:
        return False
    return all(ch in "0123456789abcdefABCDEF" for ch in value)


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    demo_script = repo_root / "scripts" / "demo_governed_flow.py"

    env = os.environ.copy()
    existing_pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        f"{repo_root}{os.pathsep}{existing_pythonpath}"
        if existing_pythonpath
        else str(repo_root)
    )

    proc = subprocess.run(
        [sys.executable, str(demo_script)],
        cwd=str(repo_root),
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )

    payload = json.loads(proc.stdout)

    assert payload.get("final_verified") is False
    assert payload.get("final_epistemic_state") == "UNKNOWN_UNLESS_EXTERNALLY_ATTESTED"

    for field in ("authorization_decision_sha256", "execution_sha256"):
        assert field in payload, f"Missing {field}"
        assert _is_sha256_hex(payload[field]), f"Invalid SHA-256 for {field}: {payload[field]!r}"

    assert "execution_outcome" in payload
    assert isinstance(payload["execution_outcome"], str) and bool(payload["execution_outcome"])

    assert _is_sha256_hex(payload.get("bundle_sha256"))
    assert _is_sha256_hex(payload.get("lineage_sha256"))

    print("OK: demo_governed_flow output and lineage hashes verified.")


if __name__ == "__main__":
    main()
