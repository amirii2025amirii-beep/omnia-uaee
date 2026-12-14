"""Generated architecture contract. Implementation is not implied."""

ARCHITECTURE_CONTRACT = {
    "name": "omnia_architecture_parser",
    "purpose": "Parse and validate structured architecture specifications",
    "dependencies": [],
    "specification": [
        "Validate module names",
        "Validate module specifications",
        "Extract dependency declarations",
        "Preserve unknown and unsupported fields"
    ]
}

def get_architecture_contract():
    return ARCHITECTURE_CONTRACT.copy()
