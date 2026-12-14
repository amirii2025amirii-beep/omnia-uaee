"""Operational build summary reporter for OMNIA v3.4 (non-VERIFIED by design)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any


def generate_build_summary(
    records: list[dict[str, Any]],
    build_id: str,
    report_output_path: str | Path | None = None,
) -> dict[str, Any]:
    filtered = [r for r in records if r.get("build_id") == build_id]

    compile_pass = sum(1 for r in filtered if r.get("compile_status") == "PASS")
    unit_test_pass = sum(1 for r in filtered if r.get("unit_test_status") == "PASS")
    hash_pass = sum(1 for r in filtered if r.get("hash_integrity") == "PASS")

    issues: list[dict[str, Any]] = []
    for r in filtered:
        reasons: list[str] = []
        if r.get("boundary_check") != "PASS":
            reasons.append(f"boundary_check={r.get('boundary_check')}")
        if r.get("compile_status") != "PASS":
            reasons.append(f"compile_status={r.get('compile_status')}")
        if r.get("unit_test_status") != "PASS":
            reasons.append(f"unit_test_status={r.get('unit_test_status')}")
        if r.get("hash_integrity") != "PASS":
            reasons.append(f"hash_integrity={r.get('hash_integrity')}")
        if reasons:
            issues.append(
                {
                    "module_name": r.get("module_name"),
                    "reasons": reasons,
                }
            )

    summary: dict[str, Any] = {
        "engine": "OMNIA_BUILDER_V3_4",
        "build_id": build_id,
        "generated_utc": datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
        "total_records": len(filtered),
        "compile_pass": compile_pass,
        "unit_test_pass": unit_test_pass,
        "hash_integrity_pass": hash_pass,
        "hash_integrity_ratio": f"{hash_pass}/{len(filtered)}",
        "issues_count": len(issues),
        "issues": issues,
        "implementation_complete": False,
        "verified": False,
    }

    if report_output_path is not None:
        out_path = Path(report_output_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    return summary
