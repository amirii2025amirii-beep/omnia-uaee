from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


class BuilderError(Exception):
    pass


def sha256_file(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_path(root, relative):
    root = root.resolve()
    target = (root / relative).resolve()
    if target != root and root not in target.parents:
        raise BuilderError(f"PATH_ESCAPE_BLOCKED: {relative}")
    return target


def load_manifest(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise BuilderError(f"MANIFEST_ERROR: {exc}")

    if not isinstance(data, dict) or not isinstance(data.get("modules"), list):
        raise BuilderError("Invalid modules list")

    policy = data.get("trust_policy", {})
    if policy.get("allow_auto_verified") is True:
        raise BuilderError("Automatic verification is forbidden")

    return data


def write_exclusive(path, content):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    fd = os.open(str(path), flags, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(content)


def render_module(name, purpose):
    purpose_json = json.dumps(purpose, ensure_ascii=True)
    name_json = json.dumps(name)
    return (
        "from dataclasses import dataclass\n\n"
        "@dataclass(frozen=True)\n"
        "class ModuleContract:\n"
        f"    name: str = {name_json}\n"
        f"    purpose: str = {purpose_json}\n"
        "    verified: bool = False\n\n"
        "def describe_module():\n"
        "    item = ModuleContract()\n"
        "    return {'name': item.name, 'purpose': item.purpose, "
        "'verified': item.verified}\n"
    )


def render_test(name):
    return (
        "import unittest\n"
        f"from omnia_dev_engine.v3_generated.{name} "
        "import describe_module\n\n"
        "class GeneratedModuleTest(unittest.TestCase):\n"
        "    def test_contract(self):\n"
        "        result = describe_module()\n"
        f"        self.assertEqual(result['name'], {name!r})\n"
        "        self.assertFalse(result['verified'])\n\n"
        "if __name__ == '__main__':\n"
        "    unittest.main()\n"
    )


def build(root, manifest_path, dry_run):
    manifest = load_manifest(manifest_path)
    control = manifest.get("boundary_control", {})
    forbidden = control.get("forbidden_targets", [])
    allowed_roots = control.get("allowed_roots", [])

    gen_rel = "omnia_dev_engine/v3_generated"
    test_rel = "omnia_dev_engine/v3_tests"
    report_rel = "omnia_dev_engine/v3_reports"

    for rel in (gen_rel, test_rel, report_rel):
        if rel not in allowed_roots:
            raise BuilderError(f"OUTPUT_ROOT_NOT_ALLOWED: {rel}")

    gen_dir = safe_path(root, gen_rel)
    test_dir = safe_path(root, test_rel)
    report_dir = safe_path(root, report_rel)

    for rel in (gen_rel, test_rel, report_rel):
        target = safe_path(root, rel)
        for blocked in forbidden:
            forbidden_path = safe_path(root, blocked)
            if target == forbidden_path or forbidden_path in target.parents:
                raise BuilderError(f"FORBIDDEN_PATH_OVERLAP: {rel}")

    results = []

    for item in manifest["modules"]:
        if not isinstance(item, dict):
            raise BuilderError("Invalid module entry")

        name = item.get("name")
        purpose = item.get("purpose", "")

        if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,47}", name):
            raise BuilderError(f"INVALID_MODULE_NAME: {name!r}")

        if not isinstance(purpose, str) or len(purpose) > 500:
            raise BuilderError(f"INVALID_PURPOSE: {name}")

        allowed = item.get("allowed_boundaries", [])
        if not all(rel in allowed for rel in (gen_rel, test_rel)):
            raise BuilderError(f"MODULE_BOUNDARY_NOT_ALLOWED: {name}")

        module_path = safe_path(root, f"{gen_rel}/{name}.py")
        test_path = safe_path(root, f"{test_rel}/test_{name}.py")

        if module_path.exists() or test_path.exists():
            raise BuilderError(f"OVERWRITE_BLOCKED: {name}")

        results.append({
            "name": name,
            "module_path": str(module_path),
            "test_path": str(test_path),
            "status": "PLANNED"
        })

    if dry_run:
        return {
            "mode": "DRY_RUN",
            "modules": results,
            "files_written": False,
            "verified": False
        }

    gen_dir.mkdir(parents=True, exist_ok=True)
    test_dir.mkdir(parents=True, exist_ok=True)
    report_dir.mkdir(parents=True, exist_ok=True)

    for result, item in zip(results, manifest["modules"]):
        name = result["name"]
        module_path = Path(result["module_path"])
        test_path = Path(result["test_path"])

        if module_path.exists() or test_path.exists():
            raise BuilderError(f"OVERWRITE_BLOCKED: {name}")

        module_created = False
        try:
            write_exclusive(
                module_path,
                render_module(name, item.get("purpose", ""))
            )
            module_created = True
            write_exclusive(test_path, render_test(name))
        except Exception:
            if module_created:
                module_path.unlink(missing_ok=True)
            raise

        compile_result = subprocess.run(
            [sys.executable, "-B", "-m", "py_compile", str(module_path)],
            capture_output=True, text=True
        )

        test_result = subprocess.run(
            [
                sys.executable, "-B", "-m", "unittest",
                "discover", "-s", str(test_dir),
                "-p", f"test_{name}.py", "-v"
            ],
            cwd=str(root),
            capture_output=True,
            text=True
        ) if compile_result.returncode == 0 else None

        result.update({
            "compile": "PASS" if compile_result.returncode == 0 else "FAIL",
            "unit_test": (
                "PASS" if test_result and test_result.returncode == 0
                else "FAIL" if test_result else "SKIP"
            ),
            "module_sha256": sha256_file(module_path),
            "test_sha256": sha256_file(test_path),
            "verified": False
        })

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    report = {
        "timestamp": timestamp,
        "engine": "OMNIA_DEV_ENGINE_V3_1",
        "modules": results,
        "verified": False
    }

    report_path = report_dir / f"build_{timestamp}.json"
    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["plan", "build"])
    parser.add_argument(
        "--manifest",
        default="omnia_dev_engine/v3_manifests/initial_build.json"
    )
    args = parser.parse_args()

    root = Path.cwd().resolve()
    manifest_path = safe_path(root, args.manifest)

    try:
        result = build(root, manifest_path, args.mode == "plan")
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({
            "status": "BLOCKED",
            "error": str(exc),
            "verified": False
        }, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
