#!/usr/bin/env bash
# 063 (self-contained): COGNITIVE STEP - OEACA section 5 Cognitive Discovery,
# REAL implementation (not a roadmap name): CapabilityDiscoveryV1 AST-parses
# the runtime trees (trust_core_v1 + v3_4_generated) and builds a
# deterministic, sha-pinned, machine-readable capability registry from the
# code itself - zero runtime coupling (reads files, never imports them).
# Sandbox measurement: 134 modules scanned -> 267 capabilities
# (100 dataclass / 109 class / 58 function).
# NEW PACKAGE (first artifact of the cognitive architecture):
#   omnia_dev_engine/cognitive/__init__.py                 (84 bytes)
#   omnia_dev_engine/cognitive/capability_discovery_v1.py  (6054 bytes)
#   tests/test_capability_discovery_v1.py                  (13 tests, 6472 bytes)
# Tests prove: real known capabilities are discovered (ComputeExecutionRouter,
# PersistentExecutionEnvelopeStore, CollectiveIntelligenceSynthesizer),
# dataclass kind detected from decorators, module sha matches file bytes,
# private names excluded, registry deterministic, fail-soft on broken modules,
# registry sha changes when source changes.
# All .new files written AND checksum-gated BEFORE any mv; on any failure
# every .new is removed. Idempotent (063_ALREADY_PRESENT), partial-state
# guard like 042-062. Post-apply invariant gate: 153 files / 1043 tests /
# 11 mocks.
# Anchor: 77d1806 (steps 042..062; 062 = execution-layer tests).
D1="omnia_dev_engine/cognitive/__init__.py"
D2="omnia_dev_engine/cognitive/capability_discovery_v1.py"
D3="tests/test_capability_discovery_v1.py"
D1_SHA="3d85dfc86bf4ea8764dd47a581be25ec1f0a47c6854d5f63c8d4dfc0539e1feb"
D2_SHA="0c700c8f4e7b3aff25ee6b9f3eded7da9241fe761b7fcc9e57e0a25790b4a380"
D3_SHA="41a91c34c79123868bb2921a306b58f2791e3fef8ae07689cfb504393a7c208a"
if [ -f "$D1" ] && [ -f "$D2" ] && [ -f "$D3" ] && echo "$D1_SHA  $D1" | sha256sum -c - >/dev/null 2>&1 && echo "$D2_SHA  $D2" | sha256sum -c - >/dev/null 2>&1 && echo "$D3_SHA  $D3" | sha256sum -c - >/dev/null 2>&1; then echo "063_ALREADY_PRESENT"; exit 0; fi
rm -f "$D1.new" "$D2.new" "$D3.new"
if [ -f "$D1" ] || [ -f "$D2" ] || [ -f "$D3" ] || [ -f "$D1.new" ] || [ -f "$D2.new" ] || [ -f "$D3.new" ]; then echo "063_PARTIAL_STATE_FAIL_STOP"; exit 1; fi
mkdir -p omnia_dev_engine/cognitive
cat > "$D1.new" <<'P63INIT'
"""OMNIA cognitive package (queue step 063+): OEACA §5/§6/§7 implementations."""
P63INIT
cat > "$D2.new" <<'P63MOD'
"""Capability discovery v1 — OEACA §5 Cognitive Discovery (queue step 063).

Discovers what this codebase can actually DO by parsing its own runtime
trees with the ast module — NOT by trusting hand-written lists. The
registry it produces is deterministic (sorted, sha-pinned) so that the
composition engine (step 064) and the genesis loop (step 065) can rely
on it as a machine-readable ground truth.

Zero runtime coupling: this module only reads files, never imports
scanned modules.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from typing import Any

SCAN_PACKAGES = (
    "omnia_dev_engine/trust_core_v1",
    "omnia_dev_engine/v3_4_generated",
)


def _module_name(repo_root: Path, path: Path) -> str:
    rel = path.relative_to(repo_root).with_suffix("")
    return ".".join(rel.parts)


@dataclass(frozen=True)
class DiscoveredCapability:
    capability_id: str
    module: str
    qualname: str
    kind: str  # "class" | "dataclass" | "function"
    docstring: str
    module_sha256: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "capability_id": self.capability_id,
            "module": self.module,
            "qualname": self.qualname,
            "kind": self.kind,
            "docstring": self.docstring,
            "module_sha256": self.module_sha256,
        }


class CapabilityDiscoveryV1:
    """AST-based discovery of real capabilities in the runtime trees."""

    def __init__(self, repo_root: str | Path, packages: tuple[str, ...] = SCAN_PACKAGES) -> None:
        self.repo_root = Path(repo_root)
        self.packages = packages

    def _parse_module(self, path: Path, package: str) -> dict[str, Any]:
        module_name = _module_name(self.repo_root, path)
        raw = path.read_bytes()
        module_sha = hashlib.sha256(raw).hexdigest()
        record: dict[str, Any] = {
            "module": module_name,
            "file": str(path.relative_to(self.repo_root)),
            "module_sha256": module_sha,
            "capabilities": [],
            "dependencies": [],
            "errors": [],
        }
        try:
            tree = ast.parse(raw.decode("utf-8"), filename=str(path))
        except SyntaxError as exc:
            record["errors"].append(f"SYNTAX:{exc.lineno}")
            return record

        record["dependencies"] = sorted(
            {
                n.module
                for n in ast.walk(tree)
                if isinstance(n, ast.ImportFrom) and n.module
            }
            | {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        )

        for node in tree.body:
            name = getattr(node, "name", "")
            if name.startswith("_") and name != "__init__":
                continue
            if isinstance(node, ast.ClassDef):
                is_dataclass = any(
                    (isinstance(dec, ast.Call) and getattr(dec.func, "id", "") == "dataclass")
                    or (isinstance(dec, ast.Name) and dec.id == "dataclass")
                    for dec in node.decorator_list
                )
                cap = DiscoveredCapability(
                    capability_id=f"{module_name}:{name}",
                    module=module_name,
                    qualname=name,
                    kind="dataclass" if is_dataclass else "class",
                    docstring=ast.get_docstring(node) or "",
                    module_sha256=module_sha,
                )
                record["capabilities"].append(cap.to_dict())
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                cap = DiscoveredCapability(
                    capability_id=f"{module_name}:{name}",
                    module=module_name,
                    qualname=name,
                    kind="function",
                    docstring=ast.get_docstring(node) or "",
                    module_sha256=module_sha,
                )
                record["capabilities"].append(cap.to_dict())
        record["capabilities"].sort(key=lambda c: c["capability_id"])
        return record

    def discover(self) -> dict[str, Any]:
        modules: list[dict[str, Any]] = []
        for package in self.packages:
            pkg_dir = self.repo_root / package
            if not pkg_dir.is_dir():
                continue
            for path in sorted(pkg_dir.rglob("*.py")):
                if "__pycache__" in path.parts:
                    continue
                modules.append(self._parse_module(path, package))
        modules.sort(key=lambda m: m["module"])
        capabilities = [
            cap for m in modules for cap in m["capabilities"]
        ]
        capabilities.sort(key=lambda c: c["capability_id"])
        registry = {
            "discovery_version": "capability_discovery_v1",
            "packages_scanned": list(self.packages),
            "modules_scanned": len(modules),
            "module_records": modules,
            "capabilities": capabilities,
        }
        registry["registry_sha256"] = hashlib.sha256(
            json.dumps(registry, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        return registry

    def query(
        self,
        registry: dict[str, Any],
        *,
        kind: str | None = None,
        module_prefix: str | None = None,
        name_contains: str | None = None,
    ) -> list[dict[str, Any]]:
        out = []
        for cap in registry["capabilities"]:
            if kind and cap["kind"] != kind:
                continue
            if module_prefix and not cap["module"].startswith(module_prefix):
                continue
            if name_contains and name_contains.lower() not in cap["qualname"].lower():
                continue
            out.append(cap)
        return out

    def to_json(self, registry: dict[str, Any]) -> str:
        return json.dumps(registry, ensure_ascii=False, sort_keys=True, indent=2)
P63MOD
cat > "$D3.new" <<'P63TST'
# OMNIA queue step 063 (2026-12-31): COGNITIVE STEP — §5 Cognitive Discovery.
# Real discovery, not a hand-written list: the registry is built by AST-
# parsing the runtime trees; tests prove it finds REAL known capabilities
# of this repo and stays deterministic and fail-soft.
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from omnia_dev_engine.cognitive.capability_discovery_v1 import (
    CapabilityDiscoveryV1,
    DiscoveredCapability,
    SCAN_PACKAGES,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


class CapabilityDiscoveryTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.disc = CapabilityDiscoveryV1(REPO_ROOT)
        cls.registry = cls.disc.discover()

    def test_registry_is_deterministic(self):
        again = self.disc.discover()
        self.assertEqual(self.registry, again)
        self.assertEqual(
            self.registry["registry_sha256"], again["registry_sha256"]
        )

    def test_scans_expected_packages_and_finds_modules(self):
        self.assertEqual(
            self.registry["packages_scanned"], list(SCAN_PACKAGES)
        )
        self.assertGreater(self.registry["modules_scanned"], 100)

    def test_discovers_real_known_capabilities(self):
        ids = {c["capability_id"] for c in self.registry["capabilities"]}
        for expected in (
            "omnia_dev_engine.trust_core_v1.compute_execution_router:ComputeExecutionRouter",
            "omnia_dev_engine.trust_core_v1.execution_envelope_store:PersistentExecutionEnvelopeStore",
            "omnia_dev_engine.trust_core_v1.collective_orchestration:CollectiveIntelligenceSynthesizer",
        ):
            self.assertIn(expected, ids)

    def test_dataclass_kind_is_detected_from_code(self):
        caps = {
            c["capability_id"]: c["kind"] for c in self.registry["capabilities"]
        }
        self.assertEqual(
            caps["omnia_dev_engine.trust_core_v1.collective_orchestration:ComputeTarget"],
            "dataclass",
        )
        self.assertEqual(
            caps["omnia_dev_engine.trust_core_v1.compute_execution_router:ExecutionEnvelope"],
            "dataclass",
        )

    def test_private_names_are_excluded(self):
        for c in self.registry["capabilities"]:
            self.assertFalse(c["qualname"].startswith("_"))

    def test_module_sha256_matches_file_content(self):
        rec = next(
            m for m in self.registry["module_records"]
            if m["module"].endswith("collective_orchestration")
        )
        real = hashlib.sha256(
            (REPO_ROOT / rec["file"]).read_bytes()
        ).hexdigest()
        self.assertEqual(rec["module_sha256"], real)
        cap = next(
            c for c in self.registry["capabilities"]
            if c["module"] == rec["module"] and c["qualname"] == "ComputeTarget"
        )
        self.assertEqual(cap["module_sha256"], real)

    def test_docstrings_are_extracted(self):
        cap = next(
            c for c in self.registry["capabilities"]
            if c["qualname"] == "ComputeExecutionRouter"
        )
        self.assertIn("envelopes", cap["docstring"])

    def test_dependencies_recorded(self):
        rec = next(
            m for m in self.registry["module_records"]
            if m["module"].endswith("compute_execution_router")
        )
        self.assertTrue(
            any("collective_orchestration" in d for d in rec["dependencies"])
        )

    def test_query_filters(self):
        dataclasses = self.disc.query(self.registry, kind="dataclass")
        self.assertTrue(dataclasses)
        self.assertTrue(all(c["kind"] == "dataclass" for c in dataclasses))
        trust_only = self.disc.query(
            self.registry, module_prefix="omnia_dev_engine.trust_core_v1"
        )
        self.assertGreater(len(trust_only), 10)
        by_name = self.disc.query(self.registry, name_contains="Synthesizer")
        self.assertEqual(
            {c["qualname"] for c in by_name}, {"CollectiveIntelligenceSynthesizer"}
        )
        empty = self.disc.query(self.registry, kind="no-such-kind")
        self.assertEqual(empty, [])

    def test_to_json_roundtrip(self):
        payload = json.loads(self.disc.to_json(self.registry))
        self.assertEqual(
            payload["registry_sha256"], self.registry["registry_sha256"]
        )

    def test_discovered_capability_is_frozen(self):
        cap = DiscoveredCapability(
            capability_id="x:y", module="x", qualname="y",
            kind="function", docstring="", module_sha256="0" * 64,
        )
        with self.assertRaises(Exception):
            cap.qualname = "z"

    def test_fail_soft_on_broken_module_in_temp_package(self):
        """A syntax-broken file must be recorded as an error, not crash discovery."""
        with tempfile.TemporaryDirectory() as td:
            pkg = Path(td) / "omnia_dev_engine" / "broken_pkg"
            pkg.mkdir(parents=True)
            (pkg / "__init__.py").write_text("")
            (pkg / "ok_mod.py").write_text(
                "def visible_capability():\n    return 1\n"
            )
            (pkg / "bad_mod.py").write_text("def broken(:\n")
            disc = CapabilityDiscoveryV1(
                td, packages=("omnia_dev_engine/broken_pkg",)
            )
            reg = disc.discover()
            self.assertEqual(reg["modules_scanned"], 3)  # __init__ + ok_mod + bad_mod
            bad = next(
                m for m in reg["module_records"]
                if m["module"].endswith("bad_mod")
            )
            self.assertEqual(len(bad["errors"]), 1)
            self.assertTrue(bad["errors"][0].startswith("SYNTAX:"))
            ok_caps = [c["qualname"] for c in reg["capabilities"]]
            self.assertEqual(ok_caps, ["visible_capability"])

    def test_registry_sha_changes_when_source_changes(self):
        with tempfile.TemporaryDirectory() as td:
            pkg = Path(td) / "pkg"
            pkg.mkdir()
            f = pkg / "mod.py"
            f.write_text("def cap_a():\n    return 1\n")
            reg1 = CapabilityDiscoveryV1(td, packages=("pkg",)).discover()
            f.write_text("def cap_a():\n    return 2\n")
            reg2 = CapabilityDiscoveryV1(td, packages=("pkg",)).discover()
            self.assertNotEqual(
                reg1["registry_sha256"], reg2["registry_sha256"]
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
P63TST
echo "$D1_SHA  $D1.new" | sha256sum -c - >/dev/null 2>&1 || { echo "063_INIT_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new" "$D3.new"; exit 1; }
echo "$D2_SHA  $D2.new" | sha256sum -c - >/dev/null 2>&1 || { echo "063_MODULE_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new" "$D3.new"; exit 1; }
echo "$D3_SHA  $D3.new" | sha256sum -c - >/dev/null 2>&1 || { echo "063_TESTS_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new" "$D3.new"; exit 1; }
mv "$D1.new" "$D1"
mv "$D2.new" "$D2"
mv "$D3.new" "$D3"
python tools/test_inventory.py | python3 -c "
import json, sys
d = json.load(sys.stdin)
t = d['totals']
ok = (t['files'] == 153 and t['tests'] == 1043 and t['mock_call_sites'] == 11)
if not ok:
    print('063_INVARIANT_FAIL: total=%d/%d/%d' % (t['files'], t['tests'], t['mock_call_sites']))
    sys.exit(1)
print('063_INVARIANT_OK: 153/1043/11 (cognitive step: +1 test file, +13 tests, + cognitive package)')
" || { echo "063_INVARIANT_GATE_FAIL"; exit 1; }
echo "063_DISCOVERY_OK"
echo "063_APPLIED"
