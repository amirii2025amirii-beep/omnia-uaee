import copy
import unittest

from omnia_dev_engine.v3_4_generated.architecture_parser import (
    parse_architecture,
    ArchitectureError,
)
from omnia_dev_engine.v3_4_generated.dependency_planner import (
    build_dependency_order,
)


def sample():
    return {
        "manifest_version": "3.4",
        "unknown_field": {"preserve": True},
        "modules": [
            {
                "name": "parser",
                "purpose": "Parse architecture",
                "dependencies": [],
                "specification": ["validate names"],
            },
            {
                "name": "planner",
                "purpose": "Plan dependencies",
                "dependencies": ["parser"],
                "specification": ["topological ordering"],
            },
        ],
    }


class V34Tests(unittest.TestCase):

    def test_parser_accepts_valid_architecture(self):
        result = parse_architecture(sample())
        self.assertEqual(len(result["modules"]), 2)

    def test_unknown_fields_preserved(self):
        result = parse_architecture(sample())
        self.assertEqual(result["unknown_field"], {"preserve": True})

    def test_input_is_not_modified(self):
        original = sample()
        snapshot = copy.deepcopy(original)
        parse_architecture(original)
        self.assertEqual(original, snapshot)

    def test_invalid_module_name_rejected(self):
        data = sample()
        data["modules"][0]["name"] = "Invalid-Name"
        with self.assertRaises(ArchitectureError):
            parse_architecture(data)

    def test_duplicate_module_rejected(self):
        data = sample()
        data["modules"].append(copy.deepcopy(data["modules"][0]))
        with self.assertRaises(ArchitectureError):
            parse_architecture(data)

    def test_dependency_order(self):
        self.assertEqual(
            build_dependency_order(sample()),
            ["parser", "planner"],
        )

    def test_unresolved_dependency_rejected(self):
        data = sample()
        data["modules"][1]["dependencies"] = ["missing"]
        with self.assertRaisesRegex(ArchitectureError, "UNRESOLVED_DEPENDENCY"):
            build_dependency_order(data)

    def test_cycle_rejected(self):
        data = sample()
        data["modules"][0]["dependencies"] = ["planner"]
        with self.assertRaisesRegex(ArchitectureError, "DEPENDENCY_CYCLE"):
            build_dependency_order(data)


if __name__ == "__main__":
    unittest.main(verbosity=2)
