from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


class BuildError(Exception):
    pass


def write_exclusive(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(content)


def load_manifest(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    modules = data.get("modules")
    if not isinstance(modules, list) or not modules:
        raise BuildError("INVALID_MODULE_LIST")

    registry = {}
    for item in modules:
        if not isinstance(item, dict):
            raise BuildError("INVALID_MODULE_ENTRY")
        name = item.get("name")
        if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,47}", name):
            raise BuildError("INVALID_MODULE_NAME")
        if name in registry:
            raise BuildError("DUPLICATE_MODULE")
        if not isinstance(item.get("purpose"), str):
            raise BuildError("INVALID_PURPOSE")
        if not isinstance(item.get("dependencies", []), list):
            raise BuildError("INVALID_DEPENDENCIES")
        if not isinstance(item.get("specification", []), list):
            raise BuildError("INVALID_SPECIFICATION")
        registry[name] = item

    for name, item in registry.items():
        for dep in item.get("dependencies", []):
            if dep not in registry:
                raise BuildError(f"UNRESOLVED_DEPENDENCY: {name} -> {dep}")

    return registry


def dependency_order(registry):
    state = {}
    order = []

    def visit(name):
        if state.get(name) == 1:
            raise BuildError("DEPENDENCY_CYCLE")
        if state.get(name) == 2:
            return
        state[name] = 1
        for dep in registry[name].get("dependencies", []):
            visit(dep)
        state[name] = 2
        order.append(name)

    for name in registry:
        visit(name)
    return order


def render_module(name, item):
    payload = {
        "name": name,
        "purpose": item["purpose"],
        "dependencies": item.get("dependencies", []),
        "specification": item.get("specification", []),
    }
    encoded = json.dumps(payload, ensure_ascii=False, indent=4)
    return (
        '"""Generated architecture contract. Implementation is not implied."""\n\n'
        f"ARCHITECTURE_CONTRACT = {encoded}\n\n"
        "def get_architecture_contract():\n"
        "    return ARCHITECTURE_CONTRACT.copy()\n"
    )


def render_test(name):
    return f'''import importlib.util
import unittest
from pathlib import Path

MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "v3_3_generated"
    / "{name}.py"
)

spec = importlib.util.spec_from_file_location("{name}", MODULE_PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class GeneratedContractTests(unittest.TestCase):
    def test_contract_exists(self):
        self.assertIsInstance(module.get_architecture_contract(), dict)

    def test_module_name(self):
        self.assertEqual(
            module.get_architecture_contract()["name"],
            "{name}"
        )


if __name__ == "__main__":
    unittest.main()
'''


def main():
    base = Path(__file__).resolve().parent
    project = base.parent
    manifest = base / "v3_2_manifests" / "architecture.json"
    generated = base / "v3_3_generated"
    tests = base / "v3_3_tests"
    reports = base / "v3_3_reports"

    registry = load_manifest(manifest)
    order = dependency_order(registry)

    targets = []
    for name in order:
        targets.extend([
            generated / f"{name}.py",
            tests / f"test_{name}.py",
        ])

    collisions = [str(path) for path in targets if path.exists()]
    if collisions:
        raise BuildError("OUTPUT_EXISTS: " + ", ".join(collisions))

    generated.mkdir(parents=True, exist_ok=True)
    tests.mkdir(parents=True, exist_ok=True)
    reports.mkdir(parents=True, exist_ok=True)

    results = []
    for name in order:
        module_path = generated / f"{name}.py"
        test_path = tests / f"test_{name}.py"

        write_exclusive(module_path, render_module(name, registry[name]))
        write_exclusive(test_path, render_test(name))

        compile(module_path.read_text(encoding="utf-8"), str(module_path), "exec")
        compile(test_path.read_text(encoding="utf-8"), str(test_path), "exec")

        results.append({
            "module": name,
            "module_sha256": hashlib.sha256(module_path.read_bytes()).hexdigest(),
            "test_sha256": hashlib.sha256(test_path.read_bytes()).hexdigest(),
            "compile": "PASS",
        })

    test_run = subprocess.run(
        [
            sys.executable, "-B", "-m", "unittest", "discover",
            "-s", str(tests), "-p", "test_*.py", "-v"
        ],
        capture_output=True,
        text=True,
    )

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    report = {
        "engine": "OMNIA_BUILDER_V3_3",
        "timestamp_utc": timestamp,
        "status": "BUILD_PASS" if test_run.returncode == 0 else "TEST_FAILURE",
        "module_count": len(order),
        "build_order": order,
        "artifacts": results,
        "tests_returncode": test_run.returncode,
        "test_output": test_run.stdout + test_run.stderr,
        "implementation_complete": False,
        "verified": False,
    }

    report_path = reports / f"build_{timestamp}.json"
    write_exclusive(report_path, json.dumps(report, indent=2, ensure_ascii=False))

    print(json.dumps({
        "engine": report["engine"],
        "status": report["status"],
        "module_count": len(order),
        "build_order": order,
        "tests_returncode": test_run.returncode,
        "report": str(report_path),
        "implementation_complete": False,
        "verified": False,
    }, indent=2))

    if test_run.returncode != 0:
        print(test_run.stdout)
        print(test_run.stderr)
        raise SystemExit(test_run.returncode)


if __name__ == "__main__":
    main()
