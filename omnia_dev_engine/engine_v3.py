from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class EngineV3Error(Exception):
    pass


class ManifestContractError(EngineV3Error):
    pass


class BoundaryViolationError(EngineV3Error):
    pass


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_manifest(manifest_path: Path) -> dict[str, Any]:
    if not manifest_path.exists():
        raise ManifestContractError(f"Manifest not found: {manifest_path}")
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ManifestContractError(f"Invalid manifest JSON: {exc}") from exc

    if not isinstance(data, dict) or not isinstance(data.get("modules"), list):
        raise ManifestContractError("Manifest must contain a 'modules' list")

    trust_policy = data.get("trust_policy") or {}
    if trust_policy.get("allow_auto_verified") is True:
        raise ManifestContractError("allow_auto_verified must not be true in manifest")

    return data


def validate_boundaries(project_root: Path, allowed_boundaries: list[str], forbidden_targets: list[str]) -> None:
    if not allowed_boundaries:
        raise BoundaryViolationError("Module must declare non-empty allowed_boundaries")

    root_resolved = project_root.resolve()
    forbidden_resolved = {(root_resolved / rel).resolve() for rel in forbidden_targets}

    for rel in allowed_boundaries:
        target = (root_resolved / rel).resolve()
        if target in forbidden_resolved or any(
            f == target or f in target.parents for f in forbidden_resolved
        ):
            raise BoundaryViolationError(f"Boundary overlaps forbidden target: {rel}")


def render_module_source(module_name: str, purpose: str) -> str:
    return f'''from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ModuleContract:
    name: str = "{module_name}"
    purpose: str = "{purpose}"
    verified: bool = False


def describe_module() -> dict[str, Any]:
    contract = ModuleContract()
    return {{
        "name": contract.name,
        "purpose": contract.purpose,
        "verified": contract.verified,
    }}
'''


def render_test_source(module_name: str) -> str:
    return f'''import unittest

from omnia_dev_engine.v3_generated.{module_name} import describe_module


class Test{"".join(part.capitalize() for part in module_name.split("_"))}(unittest.TestCase):
    def test_describe_module_not_verified(self) -> None:
        info = describe_module()
        self.assertEqual(info["name"], "{module_name}")
        self.assertFalse(info["verified"])


if __name__ == "__main__":
    unittest.main()
'''


def build_all(project_root: Path, manifest_path: Path) -> dict[str, Any]:
    manifest = load_manifest(manifest_path)
    boundary_ctrl = manifest.get("boundary_control") or {}
    forbidden_targets = [str(x) for x in (boundary_ctrl.get("forbidden_targets") or [])]

    gen_dir = project_root / "omnia_dev_engine" / "v3_generated"
    test_dir = project_root / "omnia_dev_engine" / "v3_tests"
    rep_dir = project_root / "omnia_dev_engine" / "v3_reports"
    gen_dir.mkdir(parents=True, exist_ok=True)
    test_dir.mkdir(parents=True, exist_ok=True)
    rep_dir.mkdir(parents=True, exist_ok=True)

    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    pythonpath = str(project_root)
    env["PYTHONPATH"] = f"{pythonpath}:{env['PYTHONPATH']}" if env.get("PYTHONPATH") else pythonpath

    results: list[dict[str, Any]] = []
    for item in manifest["modules"]:
        if not isinstance(item, dict) or not item.get("name"):
            raise ManifestContractError("Each module entry requires a 'name'")
        name = str(item["name"]).strip()
        purpose = str(item.get("purpose") or "OMNIA v3 generated module").strip()
        allowed = [str(b) for b in (item.get("allowed_boundaries") or [])]

        validate_boundaries(project_root, allowed, forbidden_targets)

        mod_path = gen_dir / f"{name}.py"
        test_path = test_dir / f"test_{name}.py"

        mod_path.write_text(render_module_source(name, purpose), encoding="utf-8")
        test_path.write_text(render_test_source(name), encoding="utf-8")

        comp_proc = subprocess.run(
            [sys.executable, "-B", "-m", "py_compile", str(mod_path)],
            capture_output=True,
            text=True,
            env=env,
        )
        compile_status = "PASS" if comp_proc.returncode == 0 else "FAIL"

        unit_status = "SKIP"
        test_output = ""
        test_error = ""
        if compile_status == "PASS":
            test_proc = subprocess.run(
                [sys.executable, "-B", "-m", "unittest", "discover", "-s", str(test_dir), "-p", f"test_{name}.py", "-v"],
                capture_output=True,
                text=True,
                cwd=str(project_root),
                env=env,
            )
            unit_status = "PASS" if test_proc.returncode == 0 else "FAIL"
            test_output = test_proc.stdout
            test_error = test_proc.stderr

        results.append(
            {
                "module": str(mod_path),
                "test": str(test_path),
                "compile": compile_status,
                "unit_test": unit_status,
                "test_runner": "PYTHON_STDLIB",
                "pytest": "NOT_RUN_OPTIONAL",
                "verified": False,
                "module_sha256": sha256_file(mod_path),
                "test_sha256": sha256_file(test_path),
                "test_output": test_output,
                "test_error": test_error,
            }
        )

    ts = datetime.now(timezone.utc).isoformat()
    aggregate = {
        "timestamp": ts,
        "manifest": str(manifest_path),
        "total_modules": len(results),
        "compile_pass": sum(1 for r in results if r["compile"] == "PASS"),
        "unit_test_pass": sum(1 for r in results if r["unit_test"] == "PASS"),
        "verified_declared": False,
        "results": results,
    }

    report_path = rep_dir / "latest_build_all_report.json"
    report_path.write_text(json.dumps(aggregate, indent=2, ensure_ascii=False), encoding="utf-8")
    aggregate["report_path"] = str(report_path)
    return aggregate


def main() -> int:
    parser = argparse.ArgumentParser(description="OMNIA Dev Engine v3")
    sub = parser.add_subparsers(dest="command", required=True)

    build_all_parser = sub.add_parser("build_all", help="Build all modules defined in manifest")
    build_all_parser.add_argument(
        "--manifest",
        default="omnia_dev_engine/v3_manifests/initial_build.json",
        help="Path to manifest JSON",
    )

    args = parser.parse_args()
    project_root = Path.cwd()
    manifest_path = (project_root / args.manifest).resolve()

    if args.command == "build_all":
        summary = build_all(project_root, manifest_path)
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
