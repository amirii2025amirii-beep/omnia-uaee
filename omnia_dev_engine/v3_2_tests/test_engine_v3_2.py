import unittest

from omnia_dev_engine.engine_v3_2 import (
    ArchitectureError,
    validate_modules,
    resolve_order,
)


def module(name, dependencies=None):
    return {
        "name": name,
        "purpose": "test module",
        "dependencies": dependencies or [],
        "specification": ["test"],
    }


class EngineV32Tests(unittest.TestCase):

    def test_valid_dependency_order(self):
        registry = validate_modules([
            module("parser"),
            module("planner", ["parser"]),
        ])
        self.assertEqual(
            resolve_order(registry),
            ["parser", "planner"],
        )

    def test_unresolved_dependency(self):
        with self.assertRaisesRegex(
            ArchitectureError, "UNRESOLVED_DEPENDENCY"
        ):
            validate_modules([
                module("planner", ["missing_module"]),
            ])

    def test_dependency_cycle(self):
        registry = validate_modules([
            module("alpha", ["beta"]),
            module("beta", ["alpha"]),
        ])
        with self.assertRaisesRegex(
            ArchitectureError, "DEPENDENCY_CYCLE"
        ):
            resolve_order(registry)

    def test_duplicate_module_names(self):
        with self.assertRaisesRegex(
            ArchitectureError, "Duplicate module"
        ):
            validate_modules([
                module("parser"),
                module("parser"),
            ])

    def test_invalid_module_name(self):
        with self.assertRaises(ArchitectureError):
            validate_modules([module("Invalid-Name")])

    def test_invalid_dependency_type(self):
        with self.assertRaises(ArchitectureError):
            validate_modules([module("parser", [123])])


if __name__ == "__main__":
    unittest.main(verbosity=2)
