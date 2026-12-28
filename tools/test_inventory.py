#!/usr/bin/env python3
"""Phase 94M Phase 1: grounded test-ownership inventory (OBSERVED only).

Scans every test file in the repository from two roots:

  1. tests/                         -> top-level test suite
  2. omnia_dev_engine/**/test_*.py  -> package-internal tests
     (trust_core_v1/tests, v3*/v3_2/v3_3/v3_4_tests, generated_tests)

For each file it reports, using ONLY the AST import graph (no judgment
about "groundedness depth" - that is a later phase):

  - path            : repo-relative path
  - namespace       : one of
        package-internal  (lives under omnia_dev_engine/)
        current           (imports omnia_dev_engine.*)
        jarvis-legacy     (imports the legacy jarvis.* tree)
        tools-setup       (imports tools/*.py or setup_omnia directly)
        subprocess        (tests a script/CLI by spawning it)
        other             (no recognizable owner)
  - tests           : number of collected-style test functions
                      (AST FunctionDef starting with "test"; this matched
                      `pytest --collect-only` file-by-file on the whole
                      tree when the tool was written)
  - mock_call_sites : regex count of mock.patch / Mock( / MagicMock( /
                      monkeypatch. call sites

Output is deterministic (sorted by path). Modes:
  python tools/test_inventory.py              # JSON to stdout
  python tools/test_inventory.py --markdown   # Markdown table + totals

Honesty boundary: this inventory proves ownership by import graph and
counts only. It does NOT measure how deeply each test exercises real
behavior; it is the factual baseline that Phase 94M decisions
(keep / deprecate / merge the legacy jarvis tree) will be made from.
"""
from __future__ import annotations

import ast
import json
import os
import re
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(REPO_ROOT, "tests")
PKG_DIR = os.path.join(REPO_ROOT, "omnia_dev_engine")

NAMESPACE_PACKAGE_INTERNAL = "package-internal"
NAMESPACE_CURRENT = "current"
NAMESPACE_JARVIS_LEGACY = "jarvis-legacy"
NAMESPACE_TOOLS_SETUP = "tools-setup"
NAMESPACE_SUBPROCESS = "subprocess"
NAMESPACE_OTHER = "other"

ALLOWED_NAMESPACES = (
    NAMESPACE_PACKAGE_INTERNAL,
    NAMESPACE_CURRENT,
    NAMESPACE_JARVIS_LEGACY,
    NAMESPACE_TOOLS_SETUP,
    NAMESPACE_SUBPROCESS,
    NAMESPACE_OTHER,
)

_MOCK_RE = re.compile(r"mock\.patch|Mock\(|MagicMock\(|monkeypatch\.")


def _top_level_modules(tree: ast.AST) -> set:
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                mods.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module.split(".")[0])
    return mods


def classify(rel_path: str, mods: set, src: str) -> str:
    if rel_path.startswith("omnia_dev_engine/"):
        return NAMESPACE_PACKAGE_INTERNAL
    if "omnia_dev_engine" in mods:
        return NAMESPACE_CURRENT
    if "jarvis" in mods:
        return NAMESPACE_JARVIS_LEGACY
    if "setup_omnia" in mods or "tools" in mods:
        return NAMESPACE_TOOLS_SETUP
    if "subprocess" in mods or "sys.executable" in src:
        return NAMESPACE_SUBPROCESS
    return NAMESPACE_OTHER


def scan_file(path: str) -> dict:
    rel = os.path.relpath(path, REPO_ROOT)
    with open(path, "r", encoding="utf-8") as fh:
        src = fh.read()
    tree = ast.parse(src)
    mods = _top_level_modules(tree)
    n_tests = sum(
        1
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test")
    )
    return {
        "path": rel,
        "namespace": classify(rel, mods, src),
        "tests": n_tests,
        "mock_call_sites": len(_MOCK_RE.findall(src)),
    }


def _test_files():
    files = []
    if os.path.isdir(TESTS_DIR):
        for name in sorted(os.listdir(TESTS_DIR)):
            if name.startswith("test_") and name.endswith(".py"):
                files.append(os.path.join(TESTS_DIR, name))
    if os.path.isdir(PKG_DIR):
        for base, _dirs, names in os.walk(PKG_DIR):
            for name in sorted(names):
                if name.startswith("test_") and name.endswith(".py"):
                    files.append(os.path.join(base, name))
    return sorted(files)


def inventory() -> list:
    return [scan_file(p) for p in _test_files()]


def totals(entries: list) -> dict:
    by_ns = {}
    for ns in ALLOWED_NAMESPACES:
        rows = [e for e in entries if e["namespace"] == ns]
        if rows:
            by_ns[ns] = {
                "files": len(rows),
                "tests": sum(e["tests"] for e in rows),
                "mock_call_sites": sum(e["mock_call_sites"] for e in rows),
            }
    return {
        "files": len(entries),
        "tests": sum(e["tests"] for e in entries),
        "mock_call_sites": sum(e["mock_call_sites"] for e in entries),
        "by_namespace": by_ns,
    }


def to_markdown(entries: list) -> str:
    t = totals(entries)
    lines = [
        "| path | namespace | tests | mock_call_sites |",
        "|---|---|---:|---:|",
    ]
    for e in entries:
        lines.append(
            "| %s | %s | %d | %d |" % (
                e["path"], e["namespace"], e["tests"], e["mock_call_sites"])
        )
    lines.append("")
    lines.append("TOTAL: %d files, %d tests, %d mock call sites" % (
        t["files"], t["tests"], t["mock_call_sites"]))
    for ns in sorted(t["by_namespace"]):
        row = t["by_namespace"][ns]
        lines.append("  %s: %d files, %d tests, %d mock call sites" % (
            ns, row["files"], row["tests"], row["mock_call_sites"]))
    return "\n".join(lines)


def main(argv: list) -> int:
    args = list(argv)
    as_json = True
    if args and args[0] == "--markdown":
        as_json = False
        args = args[1:]
    if args:
        sys.stderr.write("UNKNOWN_ARG:%s\n" % args[0])
        return 2
    entries = inventory()
    if as_json:
        print(json.dumps(
            {"totals": totals(entries), "entries": entries},
            indent=2, sort_keys=False))
    else:
        print(to_markdown(entries))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
