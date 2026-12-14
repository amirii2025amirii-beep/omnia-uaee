from __future__ import annotations

import ast
import json
from pathlib import Path


def inspect_python_file(path: Path, repo_root: Path) -> dict[str, object]:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    classes: list[str] = []
    functions: list[str] = []
    test_methods: list[str] = []

    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            classes.append(node.name)
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name.startswith("test_"):
                    test_methods.append(f"{node.name}.{item.name}")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.append(node.name)

    return {
        "path": path.relative_to(repo_root).as_posix(),
        "size_bytes": path.stat().st_size,
        "line_count": len(source.splitlines()),
        "classes": classes,
        "functions": functions,
        "test_methods": test_methods,
    }


def main() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    pkg_dir = repo_root / "omnia_dev_engine" / "trust_core_v1"
    tests_dir = pkg_dir / "tests"
    reports_dir = pkg_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    module_files = sorted(
        p
        for p in pkg_dir.glob("*.py")
        if p.name != "__init__.py"
    )
    test_files = sorted(
        p
        for p in tests_dir.glob("test_*.py")
    )
    helper_reports = sorted(
        p.relative_to(repo_root).as_posix()
        for p in reports_dir.glob("*.py")
    )

    modules_summary = [inspect_python_file(p, repo_root) for p in module_files]
    tests_summary = [inspect_python_file(p, repo_root) for p in test_files]
    total_test_methods = sum(len(t["test_methods"]) for t in tests_summary)

    summary = {
        "project": "OMNIA",
        "scope": "PHASES_0_TO_28",
        "isolated_package": "omnia_dev_engine/trust_core_v1",
        "preservation_mode": "ADDITIVE_ISOLATED_NON_DESTRUCTIVE",
        "module_count": len(modules_summary),
        "test_file_count": len(tests_summary),
        "discovered_test_method_count": total_test_methods,
        "report_scripts": helper_reports,
        "verified": False,
        "epistemic_state": "UNKNOWN_UNLESS_EXTERNALLY_ATTESTED",
        "modules": modules_summary,
        "tests": tests_summary,
    }

    out_json = reports_dir / "structure_summary_0_28.json"
    out_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    compact_view = {
        "isolated_package": summary["isolated_package"],
        "module_count": summary["module_count"],
        "test_file_count": summary["test_file_count"],
        "discovered_test_method_count": summary["discovered_test_method_count"],
        "report_scripts": summary["report_scripts"],
        "summary_file": out_json.relative_to(repo_root).as_posix(),
        "module_names": [Path(m["path"]).name for m in modules_summary],
        "test_file_names": [Path(t["path"]).name for t in tests_summary],
        "verified": False,
    }
    print(json.dumps(compact_view, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
