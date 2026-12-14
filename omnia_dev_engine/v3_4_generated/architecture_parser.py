import copy
import re


class ArchitectureError(Exception):
    pass


def parse_architecture(data):
    if not isinstance(data, dict):
        raise ArchitectureError("MANIFEST_MUST_BE_OBJECT")

    modules = data.get("modules")
    if not isinstance(modules, list) or not modules:
        raise ArchitectureError("MODULES_MUST_BE_NONEMPTY_LIST")

    result = copy.deepcopy(data)
    seen = set()

    for item in result["modules"]:
        if not isinstance(item, dict):
            raise ArchitectureError("INVALID_MODULE_ENTRY")

        name = item.get("name")
        if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,47}", name):
            raise ArchitectureError("INVALID_MODULE_NAME")

        if name in seen:
            raise ArchitectureError("DUPLICATE_MODULE")
        seen.add(name)

        if not isinstance(item.get("purpose"), str) or not item["purpose"].strip():
            raise ArchitectureError("INVALID_PURPOSE")

        deps = item.get("dependencies", [])
        specs = item.get("specification", [])

        if not isinstance(deps, list) or not all(
            isinstance(dep, str) and dep for dep in deps
        ):
            raise ArchitectureError("INVALID_DEPENDENCIES")

        if len(deps) != len(set(deps)):
            raise ArchitectureError("DUPLICATE_DEPENDENCY")

        if not isinstance(specs, list) or not all(
            isinstance(part, str) for part in specs
        ):
            raise ArchitectureError("INVALID_SPECIFICATION")

        item.setdefault("dependencies", [])
        item.setdefault("specification", [])

    return result
