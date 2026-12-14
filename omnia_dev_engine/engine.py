import argparse
import json
import subprocess
import sys
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
GENERATED = ROOT / "generated"
LOGS = ROOT / "logs"

def create_module(name):
    if not name.isidentifier():
        raise ValueError("Invalid module name")
    target = GENERATED / f"{name}.py"
    if target.exists():
        raise FileExistsError(target)
    target.write_text(
        '"""OMNIA generated module."""\n'
        f'MODULE_NAME = "{name}"\n'
        'MODULE_STATUS = "SCAFFOLDED"\n'
        'def health_check():\n'
        '    return {"module": MODULE_NAME, "status": MODULE_STATUS}\n',
        encoding="utf-8"
    )
    return target

def validate(path):
    result = subprocess.run(
        [sys.executable, "-m", "py_compile", str(path)],
        capture_output=True, text=True
    )
    return {
        "compile": "PASS" if result.returncode == 0 else "FAIL",
        "stderr": result.stderr
    }

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["create", "validate", "inventory"])
    parser.add_argument("--name")
    args = parser.parse_args()
    GENERATED.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)

    if args.action == "create":
        if not args.name:
            parser.error("--name is required")
        path = create_module(args.name)
        result = {"created": str(path), **validate(path)}
    elif args.action == "validate":
        result = {
            str(p): validate(p)
            for p in sorted(GENERATED.glob("*.py"))
        }
    else:
        result = {
            "generated_modules": [
                p.name for p in sorted(GENERATED.glob("*.py"))
            ]
        }

    result["timestamp"] = datetime.now(timezone.utc).isoformat()
    output = json.dumps(result, indent=2)
    log = LOGS / "engine_history.jsonl"
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps(result) + "\n")
    print(output)

if __name__ == "__main__":
    main()
