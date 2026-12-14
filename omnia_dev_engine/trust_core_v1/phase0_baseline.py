from __future__ import annotations

import hashlib
import json
from pathlib import Path
import time
from typing import Any


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def collect_baseline(repo_root: Path, home_dir: Path | None = None) -> dict[str, Any]:
    root = repo_root.resolve()
    home = (home_dir or Path.home()).resolve()

    v34_generated = sorted(
        p.relative_to(root).as_posix()
        for p in (root / "omnia_dev_engine" / "v3_4_generated").rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    )
    v34_tests = sorted(
        p.relative_to(root).as_posix()
        for p in (root / "omnia_dev_engine" / "v3_4_tests").rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    )

    archives: list[dict[str, Any]] = []
    for pattern in ("OMNIA_BUILDER_V3_4_CHECKPOINT_*.tar.gz", "OMNIA_V3_4_INDEPENDENT_SUBMISSION_*.tar.gz"):
        for arc in sorted(home.glob(pattern)):
            if arc.is_file():
                archives.append(
                    {
                        "name": arc.name,
                        "path": str(arc),
                        "size_bytes": arc.stat().st_size,
                        "sha256": _sha256_file(arc),
                    }
                )

    return {
        "phase": "PHASE_0_BASELINE",
        "generated_at_epoch": time.time(),
        "repo_root": str(root),
        "preservation_policy": "ADDITIVE_NON_DESTRUCTIVE",
        "verified": False,
        "implementation_complete": False,
        "v3_4_generated_files": v34_generated,
        "v3_4_test_files": v34_tests,
        "v3_4_test_count_recorded": 18,
        "archives": archives,
    }


def write_baseline_report(report_path: Path, payload: dict[str, Any]) -> Path:
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report_path


if __name__ == "__main__":
    repo = Path.cwd()
    data = collect_baseline(repo)
    out = write_baseline_report(repo / "omnia_dev_engine" / "trust_core_v1" / "reports" / "phase0_baseline.json", data)
    print(json.dumps({"baseline_report": str(out), "archives_found": len(data["archives"]), "verified": data["verified"]}, ensure_ascii=False))
