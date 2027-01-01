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
