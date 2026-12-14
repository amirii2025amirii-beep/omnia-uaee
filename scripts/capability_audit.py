#!/usr/bin/env python3
from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PACKAGES = ("omnia_dev_engine", "jarvis")
EXCLUDE_PARTS = {"backups", "generated_tests", "__pycache__"}


def iter_modules() -> list[Path]:
    files: list[Path] = []
    for pkg in PACKAGES:
        base = ROOT / pkg
        if not base.exists():
            continue
        for p in base.rglob("*.py"):
            parts = set(p.parts)
            if parts & EXCLUDE_PARTS:
                continue
            if p.name.endswith(".bak.py") or ".bak" in p.name or ".backup" in p.name:
                continue
            files.append(p)
    return sorted(files)


def load_test_corpus() -> list[str]:
    corpus: list[str] = []
    for d in (ROOT / "tests", *ROOT.glob("*/tests"), *ROOT.glob("*/*_tests"), *ROOT.glob("*/*/*_tests")):
        if d.is_dir():
            for t in d.glob("test_*.py"):
                try:
                    corpus.append(t.read_text(encoding="utf-8", errors="replace"))
                except OSError:
                    pass
    return corpus


def dotted_name(p: Path) -> str:
    return ".".join(p.with_suffix("").relative_to(ROOT).parts)


def main() -> int:
    corpus = load_test_corpus()
    records = []
    for p in iter_modules():
        name = dotted_name(p)
        rel = str(p.relative_to(ROOT))
        try:
            importlib.import_module(name)
            importable = True
            error = None
        except Exception as exc:
            importable = False
            error = f"{type(exc).__name__}: {exc}"
        stem = p.stem
        referenced = any(stem in text for text in corpus)
        if not importable:
            status = "BROKEN_IMPORT"
        elif referenced:
            status = "TESTED"
        else:
            status = "IMPORTABLE_UNTESTED"
        records.append({
            "module": name,
            "path": rel,
            "loc": len(p.read_text(encoding="utf-8", errors="replace").splitlines()),
            "status": status,
            "error": error,
        })

    counts: dict[str, int] = {}
    for r in records:
        counts[r["status"]] = counts.get(r["status"], 0) + 1

    out = ROOT / "docs" / "capability_audit.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"Total modules: {len(records)}")
    for k in sorted(counts):
        print(f"  {k}: {counts[k]}")
    print(f"Full report: {out}")
    print("\nBROKEN_IMPORT modules:")
    for r in records:
        if r["status"] == "BROKEN_IMPORT":
            print(f"  {r['path']} -> {r['error']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
