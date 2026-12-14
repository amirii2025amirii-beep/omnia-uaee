from .architecture_parser import parse_architecture, ArchitectureError


def build_dependency_order(architecture):
    parsed = parse_architecture(architecture)
    modules = {item["name"]: item for item in parsed["modules"]}

    for name, item in modules.items():
        for dependency in item["dependencies"]:
            if dependency not in modules:
                raise ArchitectureError(
                    f"UNRESOLVED_DEPENDENCY: {name} -> {dependency}"
                )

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

        for dependency in modules[name]["dependencies"]:
            visit(dependency)

        stack.pop()
        state[name] = 2
        order.append(name)

    for name in modules:
        visit(name)

    return order
