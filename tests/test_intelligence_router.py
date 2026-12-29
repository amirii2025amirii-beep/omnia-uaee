# DEPRECATED (OMNIA queue step 055, Phase 94M Phase 2, 2026-12-29):
# jarvis-legacy tree test - kept as-is per docs/OMNIA_LEGACY_TREE_DISPOSITION_20261229.md.
# Gradual merge into omnia_dev_engine is planned (queue step 056). Do NOT extend this file.
import unittest

from jarvis.models.intelligence_router import IntelligenceRouter


class IntelligenceRouterTests(unittest.TestCase):

    def setUp(self):
        self.router = IntelligenceRouter()

    def test_default_route_is_offline(self):
        result = self.router.route()
        self.assertEqual(result.provider, "mock")
        self.assertEqual(result.runtime, "LOCAL_DETERMINISTIC")

    def test_unknown_task_rejected(self):
        with self.assertRaises(ValueError):
            self.router.route(task_type="unknown_task")

    def test_unimplemented_provider_rejected(self):
        with self.assertRaises(ValueError):
            self.router.route(task_type="reasoning", provider="google")

    def test_live_provider_requires_permission(self):
        with self.assertRaises(PermissionError):
            self.router.route(
                task_type="reasoning",
                provider="openai",
                model="explicit-model"
            )

    def test_live_provider_requires_model(self):
        with self.assertRaises(ValueError):
            self.router.route(
                task_type="reasoning",
                provider="openai",
                allow_live=True
            )

    def test_quantum_backend_not_claimed_connected(self):
        result = self.router.route(task_type="quantum")
        self.assertEqual(
            result.runtime,
            "QUANTUM_BACKEND_NOT_CONNECTED"
        )

    def test_provider_catalog(self):
        catalog = self.router.catalog()
        self.assertTrue(catalog["mock"]["implemented"])
        self.assertFalse(catalog["google"]["implemented"])


if __name__ == "__main__":
    unittest.main()
