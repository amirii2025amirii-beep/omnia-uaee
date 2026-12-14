import ast
import json
import hashlib
import subprocess
import sys
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent
GENERATED = ROOT / "generated"
TESTS = ROOT / "generated_tests"
LOGS = ROOT / "logs"

def record(event):
    LOGS.mkdir(parents=True, exist_ok=True)
    event["timestamp"] = datetime.now(timezone.utc).isoformat()
    with (LOGS / "engine_v2_history.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(event) + "\n")
    print(json.dumps(event, indent=2))

def build(name):
    if not name.isidentifier():
        raise ValueError("Invalid module name")

    GENERATED.mkdir(parents=True, exist_ok=True)
    TESTS.mkdir(parents=True, exist_ok=True)

    module = GENERATED / f"{name}.py"
    test = TESTS / f"test_{name}.py"

    if module.exists() or test.exists():
        raise FileExistsError("Target already exists; nothing overwritten")

    source = (
        '"""Generated OMNIA component."""\n'
        f'MODULE_NAME = "{name}"\n'
        'MODULE_STATUS = "GENERATED"\n'
        'def health_check():\n'
        '    return {"module": MODULE_NAME, "status": MODULE_STATUS}\n'
    )

    test_source = (
        "import importlib.util\n"
        "from pathlib import Path\n"
        f"MODULE = Path(__file__).resolve().parents[1] / 'generated' / '{name}.py'\n"
        "SPEC = importlib.util.spec_from_file_location('generated_module', MODULE)\n"
        "MOD = importlib.util.module_from_spec(SPEC)\n"
        "SPEC.loader.exec_module(MOD)\n"
        "def test_health_check():\n"
        "    result = MOD.health_check()\n"
        f"    assert result == {{'module': '{name}', 'status': 'GENERATED'}}\n"
    )

    ast.parse(source)
    ast.parse(test_source)
    module.write_text(source, encoding="utf-8")
    test.write_text(test_source, encoding="utf-8")

    compile_result = subprocess.run(
        [sys.executable, "-B", "-m", "py_compile", str(module), str(test)],
        capture_output=True, text=True
    )

    if compile_result.returncode:
        record({"status": "COMPILE_FAILED", "stderr": compile_result.stderr})
        return

    test_result = subprocess.run(
        [sys.executable, "-B", "-m", "pytest", "-q", str(test)],
        capture_output=True, text=True
    )

    digest = hashlib.sha256(
        (source + test_source).encode("utf-8")
    ).hexdigest()

    record({
        "module": str(module),
        "test": str(test),
        "compile": "PASS",
        "unit_test": "PASS" if test_result.returncode == 0 else "FAIL",
        "test_output": test_result.stdout,
        "test_error": test_result.stderr,
        "sha256": digest
    })

def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["build", "inventory"])
    parser.add_argument("--name")
    args = parser.parse_args()

    if args.action == "build":
        if not args.name:
            parser.error("--name is required")
        build(args.name)
    else:
        record({
            "modules": sorted(p.name for p in GENERATED.glob("*.py")),
            "tests": sorted(p.name for p in TESTS.glob("test_*.py"))
        })

if __name__ == "__main__":
    main()
