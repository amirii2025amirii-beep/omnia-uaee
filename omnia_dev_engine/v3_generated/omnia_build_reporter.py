from dataclasses import dataclass

@dataclass(frozen=True)
class ModuleContract:
    name: str = "omnia_build_reporter"
    purpose: str = "Represent build and test outcomes"
    verified: bool = False

def describe_module():
    item = ModuleContract()
    return {'name': item.name, 'purpose': item.purpose, 'verified': item.verified}
