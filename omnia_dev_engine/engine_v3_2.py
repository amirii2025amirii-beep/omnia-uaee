from __future__ import annotations

import json
import re
import sys
from pathlib import Path


class ArchitectureError(Exception):
    pass


def load_architecture(path):
    data = json.loads(path.read_text(encoding="utf-8"))

    if not isinstance(data, dict):
        raise ArchitectureError("Manifest must be an object")

    modules = data.get("modules")
    if not isinstance(modules, list) or not modules:
        raise ArchitectureError("Modules must be a non-empty list")

    return data


def validate_modules(modules):
    registry = {}

    for item in modules:
        if not isinstance(item, dict):
            raise ArchitectureError("Invalid module entry")

        name = item.get("name")

        if not isinstance(name, str) or not re.fullmatch(
            r"[a-z][a-z0-9_]{0,47}", name
        ):
            raise ArchitectureError(f"Invalid module name: {name!r}")

        if name in registry:
            raise ArchitectureError(f"Duplicate module: {name}")

        if not isinstance(item.get("purpose"), str):
            raise ArchitectureError(f"Invalid purpose: {name}")

        dependencies = item.get("dependencies", [])
        specification = item.get("specification", [])

        if not isinstance(dependencies, list) or not all(
            isinstance(dep, str) for dep in dependencies
        ):
            raise ArchitectureError(f"Invalid dependencies: {name}")

        if not isinstance(specification, list) or not all(
            isinstance(part, str) for part in specification
        ):
            raise ArchitectureError(f"Invalid specification: {name}")

        registry[name] = item

    for name, item in registry.items():
        for dep in item.get("dependencies", []):
            if dep not in registry:
                raise ArchitectureError(
                    f"UNRESOLVED_DEPENDENCY: {name} -> {dep}"
                )

    return registry


def resolve_order(registry):
    state = {}
    order = []
    stack = []

    def visit(name):
        current = state.get(name, 0)

        if current == 2:
            return

        if current == 1:
            cycle = stack[stack.index(name):] + [name]
            raise ArchitectureError(
                "DEPENDENCY_CYCLE: " + " -> ".join(cycle)
            )

        state[name] = 1
        stack.append(name)

        for dependency in registry[name].get("dependencies", []):
            visit(dependency)

        stack.pop()
        state[name] = 2
        order.append(name)

    for name in registry:
        visit(name)

    return order


def main():
    root = Path(__file__).resolve().parent.parent
    manifest = root / "omnia_dev_engine" / "v3_2_manifests" / "architecture.json"

    try:
        architecture = load_architecture(manifest)
        registry = validate_modules(architecture["modules"])
        order = resolve_order(registry)

        result = {
            "engine": "OMNIA_BUILDER_V3_2",
            "status": "PLAN_PASS",
            "module_count": len(registry),
            "build_order": order,
            "specifications_preserved": True,
            "files_generated": False,
            "verified": False
        }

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
    sys.exit(main())
