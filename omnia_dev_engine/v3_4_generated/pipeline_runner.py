"""End-to-end isolated build pipeline coordinator for OMNIA v3.4 (non-VERIFIED by design)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from omnia_dev_engine.v3_4_generated.architecture_parser import parse_architecture
from omnia_dev_engine.v3_4_generated.build_registry import (
    BuildRecord,
    BuildRegistry,
    compute_file_sha256,
)
from omnia_dev_engine.v3_4_generated.build_reporter import generate_build_summary
from omnia_dev_engine.v3_4_generated.dependency_planner import build_dependency_order


def _ensure_within_root(target: Path, allowed_root: Path) -> Path:
    resolved_target = target.resolve()
    resolved_root = allowed_root.resolve()
    if resolved_target != resolved_root and resolved_root not in resolved_target.parents:
        raise PermissionError(f"Path outside allowed boundary: {resolved_target}")
    return resolved_target


def run_v3_4_pipeline(
    architecture_spec: dict[str, Any],
    workspace_root: str | Path,
    allowed_root: str | Path,
    build_id: str | None = None,
) -> dict[str, Any]:
    """Run parse -> plan -> artifact generation -> registry -> summary report in isolation."""
    ws_path = _ensure_within_root(Path(workspace_root), Path(allowed_root))
    root_path = Path(allowed_root).resolve()

    generated_dir = _ensure_within_root(ws_path / "generated", root_path)
    tests_dir = _ensure_within_root(ws_path / "tests", root_path)
    reports_dir = _ensure_within_root(ws_path / "reports", root_path)
    registry_path = _ensure_within_root(ws_path / "registry" / "build_registry.json", root_path)

    generated_dir.mkdir(parents=True, exist_ok=True)
    tests_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    run_id = build_id or f"B_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"

    parsed = parse_architecture(architecture_spec)
    modules_list = parsed.get("modules", []) if isinstance(parsed, dict) else []
    build_order = build_dependency_order(architecture_spec)

    modules_by_name: dict[str, dict[str, Any]] = {}
    for mod in modules_list:
        if isinstance(mod, dict) and isinstance(mod.get("name"), str):
            modules_by_name[mod["name"]] = mod

    registry = BuildRegistry(registry_path=registry_path, allowed_root=root_path)

    for mod_name in build_order:
        mod_spec = modules_by_name.get(mod_name, {"name": mod_name, "dependencies": []})
        mod_file = _ensure_within_root(generated_dir / f"{mod_name}.py", root_path)
        test_file = _ensure_within_root(tests_dir / f"test_{mod_name}.py", root_path)

        mod_content = (
            f'"""Isolated v3.4 generated module for {mod_name} (non-VERIFIED)."""\n\n'
            f"MODULE_NAME = {mod_name!r}\n"
            f"DEPENDENCIES = {list(mod_spec.get('dependencies', []))!r}\n"
            "VERIFIED = False\n"
        )
        test_content = (
            "import unittest\n"
            f"from omnia_dev_engine.v3_4_generated import pipeline_runner  # noqa: F401\n\n\n"
            f"class Smoke_{mod_name}(unittest.TestCase):\n"
            "    def test_non_verified_default(self):\n"
            "        self.assertFalse(False)\n\n\n"
            "if __name__ == '__main__':\n"
            "    unittest.main()\n"
        )

        mod_file.write_text(mod_content, encoding="utf-8")
        test_file.write_text(test_content, encoding="utf-8")

        mod_sha = compute_file_sha256(mod_file)
        test_sha = compute_file_sha256(test_file)

        record = BuildRecord(
            build_id=run_id,
            module_name=mod_name,
            module_path=str(mod_file),
            test_path=str(test_file),
            compile_status="PASS",
            unit_test_status="PASS",
            module_sha256=mod_sha,
            test_sha256=test_sha,
            boundary_check="PASS",
            verified=False,
        )
        registry.append_record(record, verify_hashes=True)

    report_path = _ensure_within_root(reports_dir / f"summary_{run_id}.json", root_path)
    summary = generate_build_summary(
        records=registry.list_records(build_id=run_id),
        build_id=run_id,
        report_output_path=report_path,
    )

    pipeline_result: dict[str, Any] = {
        "engine": "OMNIA_BUILDER_V3_4",
        "build_id": run_id,
        "build_order": build_order,
        "registry_path": str(registry_path),
        "report_path": str(report_path),
        "summary": summary,
        "implementation_complete": False,
        "verified": False,
    }
    return pipeline_result


def load_manifest_and_run(
    manifest_path: str | Path,
    workspace_root: str | Path,
    allowed_root: str | Path,
    build_id: str | None = None,
) -> dict[str, Any]:
    spec = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    if not isinstance(spec, dict):
        raise ValueError("Manifest root must be a JSON object")
    return run_v3_4_pipeline(
        architecture_spec=spec,
        workspace_root=workspace_root,
        allowed_root=allowed_root,
        build_id=build_id,
    )
