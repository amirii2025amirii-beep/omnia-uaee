"""Generated architecture contract. Implementation is not implied."""

ARCHITECTURE_CONTRACT = {
    "name": "omnia_dependency_planner",
    "purpose": "Resolve module dependencies and produce a safe build order",
    "dependencies": [
        "omnia_architecture_parser"
    ],
    "specification": [
        "Validate dependency references",
        "Detect dependency cycles",
        "Generate topological build order",
        "Reject unresolved dependencies"
    ]
}

def get_architecture_contract():
    return ARCHITECTURE_CONTRACT.copy()
