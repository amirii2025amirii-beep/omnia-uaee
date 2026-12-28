"""Queue step 052: tests for tools/test_inventory.py (Phase 94M Phase 1).

Additive test-only artifact. The inventory tool must stay a faithful,
deterministic OBSERVED-only scanner: every top-level tests/test_*.py file
appears exactly once, test counts are re-derived independently via AST,
namespaces come from a closed set, and known-owner sample files classify
as expected. No hardcoded totals: the suite grows, the inventory grows.
"""
from __future__ import annotations

import ast
import importlib.util
import os
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL_PATH = os.path.join(REPO_ROOT, "tools", "test_inventory.py")
TESTS_DIR = os.path.join(REPO_ROOT, "tests")

REQUIRED_FIELDS = ("path", "namespace", "tests", "mock_call_sites")


def _load_tool():
    spec = importlib.util.spec_from_file_location("test_inventory", TOOL_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestInventoryToolTests(unittest.TestCase):
    """Contract tests for the Phase 94M Phase 1 inventory tool."""

    @classmethod
    def setUpClass(cls):
        cls.tool = _load_tool()
        cls.entries = cls.tool.inventory()

    def test_every_top_level_test_file_appears_exactly_once(self) -> None:
        on_disk = sorted(
            name for name in os.listdir(TESTS_DIR)
            if name.startswith("test_") and name.endswith(".py")
        )
        in_inv = sorted(
            os.path.basename(e["path"]) for e in self.entries
            if e["namespace"] != self.tool.NAMESPACE_PACKAGE_INTERNAL
        )
        self.assertEqual(in_inv, on_disk)

    def test_every_entry_has_required_fields_and_types(self) -> None:
        for entry in self.entries:
            for field in REQUIRED_FIELDS:
                self.assertIn(field, entry)
            self.assertIsInstance(entry["tests"], int)
            self.assertIsInstance(entry["mock_call_sites"], int)
            self.assertGreaterEqual(entry["tests"], 0)
            self.assertTrue(entry["path"].endswith(".py"))

    def test_namespaces_come_from_the_closed_set(self) -> None:
        for entry in self.entries:
            self.assertIn(entry["namespace"], self.tool.ALLOWED_NAMESPACES)

    def test_test_counts_match_independent_ast_recount(self) -> None:
        for entry in self.entries:
            path = os.path.join(REPO_ROOT, entry["path"])
            tree = ast.parse(open(path, encoding="utf-8").read())
            recount = sum(
                1 for node in ast.walk(tree)
                if isinstance(node, ast.FunctionDef)
                and node.name.startswith("test")
            )
            self.assertEqual(
                entry["tests"], recount,
                "count drift in %s" % entry["path"])

    def test_known_owner_samples_classify_correctly(self) -> None:
        by_name = {
            os.path.basename(e["path"]): e for e in self.entries
        }
        self.assertEqual(
            by_name["test_action_registry_v1.py"]["namespace"],
            self.tool.NAMESPACE_JARVIS_LEGACY)
        self.assertEqual(
            by_name["test_workflow_engine.py"]["namespace"],
            self.tool.NAMESPACE_CURRENT)
        self.assertEqual(
            by_name["test_governance_audit.py"]["namespace"],
            self.tool.NAMESPACE_SUBPROCESS)


if __name__ == "__main__":
    unittest.main(verbosity=2)
