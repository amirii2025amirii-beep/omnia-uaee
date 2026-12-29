# DEPRECATED (OMNIA queue step 055, Phase 94M Phase 2, 2026-12-29):
# jarvis-legacy tree test - kept as-is per docs/OMNIA_LEGACY_TREE_DISPOSITION_20261229.md.
# Gradual merge into omnia_dev_engine is planned (queue step 056). Do NOT extend this file.
import tempfile
import unittest
from pathlib import Path

from jarvis.trust.source_registry_v1 import (
    SourceRegistry,
    SourceRegistryError,
    DuplicateSourceError,
    SourceNotFoundError,
)


class SourceRegistryTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "sources.db"
        self.registry = SourceRegistry(self.db)

    def tearDown(self):
        self.temp.cleanup()

    def register(self, source_id="source-001", **kwargs):
        values = {
            "source_id": source_id,
            "source_type": "DOCUMENT",
            "locator": "local://document-001",
        }
        values.update(kwargs)
        return self.registry.register_source(**values)

    def test_registration(self):
        source = self.register()
        self.assertEqual(source["source_id"], "source-001")

    def test_default_trust_status_unknown(self):
        source = self.register()
        self.assertEqual(source["trust_status"], "UNKNOWN")

    def test_duplicate_source_rejected(self):
        self.register()
        with self.assertRaises(DuplicateSourceError):
            self.register()

    def test_retrieval(self):
        self.register()
        self.assertEqual(
            self.registry.get_source(
                "source-001"
            )["locator"],
            "local://document-001",
        )

    def test_listing(self):
        self.register("source-001")
        self.register("source-002")
        self.assertEqual(
            len(self.registry.list_sources()), 2
        )

    def test_source_type_filter(self):
        self.register("source-001", source_type="DOCUMENT")
        self.register("source-002", source_type="API")
        self.assertEqual(
            len(self.registry.list_sources("API")), 1
        )

    def test_metadata_registration(self):
        source = self.register(
            metadata={"format": "json"}
        )
        self.assertEqual(
            source["metadata"]["format"], "json"
        )

    def test_invalid_metadata_rejected(self):
        with self.assertRaises(SourceRegistryError):
            self.register(metadata=["invalid"])

    def test_invalid_identifier_rejected(self):
        with self.assertRaises(SourceRegistryError):
            self.register(source_id=" ")

    def test_missing_locator_rejected(self):
        with self.assertRaises(SourceRegistryError):
            self.register(locator="")

    def test_update_source(self):
        self.register()
        source = self.registry.update_source(
            "source-001",
            locator="https://example.invalid/source",
            title="Updated title",
            metadata={"revision": 2},
        )
        self.assertEqual(
            source["title"], "Updated title"
        )
        self.assertEqual(
            source["metadata"]["revision"], 2
        )

    def test_independence_group_is_metadata(self):
        source = self.register(
            independence_group="group-1"
        )
        self.assertEqual(
            source["independence_group"], "group-1"
        )
        self.assertEqual(source["trust_status"], "UNKNOWN")

    def test_trust_status_recording(self):
        self.register()
        source = self.registry.record_trust_status(
            "source-001",
            "OBSERVED",
            actor="test",
            reason="Explicit observation record",
        )
        self.assertEqual(source["trust_status"], "OBSERVED")

    def test_invalid_trust_status_rejected(self):
        self.register()
        with self.assertRaises(SourceRegistryError):
            self.registry.record_trust_status(
                "source-001", "AUTHORIZED"
            )

    def test_event_history(self):
        self.register()
        self.registry.update_source(
            "source-001", title="New title"
        )
        history = self.registry.get_history("source-001")
        types = [item["event_type"] for item in history]
        self.assertIn("SOURCE_REGISTERED", types)
        self.assertIn("SOURCE_UPDATED", types)

    def test_persistence(self):
        self.register()
        second = SourceRegistry(self.db)
        self.assertEqual(
            second.get_source("source-001")["source_id"],
            "source-001",
        )

    def test_missing_source_rejected(self):
        with self.assertRaises(SourceNotFoundError):
            self.registry.get_source("missing")

    def test_no_update_fields_rejected(self):
        self.register()
        with self.assertRaises(SourceRegistryError):
            self.registry.update_source("source-001")


if __name__ == "__main__":
    unittest.main(verbosity=2)
