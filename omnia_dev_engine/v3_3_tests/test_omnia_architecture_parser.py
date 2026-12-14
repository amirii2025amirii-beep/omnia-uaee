import importlib.util
import unittest
from pathlib import Path

MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "v3_3_generated"
    / "omnia_architecture_parser.py"
)

spec = importlib.util.spec_from_file_location("omnia_architecture_parser", MODULE_PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class GeneratedContractTests(unittest.TestCase):
    def test_contract_exists(self):
        self.assertIsInstance(module.get_architecture_contract(), dict)

    def test_module_name(self):
        self.assertEqual(
            module.get_architecture_contract()["name"],
            "omnia_architecture_parser"
        )


if __name__ == "__main__":
    unittest.main()
