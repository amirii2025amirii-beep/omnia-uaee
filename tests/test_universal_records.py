# DEPRECATED (OMNIA queue step 055, Phase 94M Phase 2, 2026-12-29):
# jarvis-legacy tree test - kept as-is per docs/OMNIA_LEGACY_TREE_DISPOSITION_20261229.md.
# Gradual merge into omnia_dev_engine is planned (queue step 056). Do NOT extend this file.
import unittest

from jarvis.trust.records import (
    RecordType,
    RecordStatus,
    UniversalRecord,
)


class UniversalRecordTests(unittest.TestCase):

    def make_record(self, **changes):
        values = {
            "record_id": "record-001",
            "record_type": RecordType.CLAIM,
            "schema_version": "1.0",
            "created_at": "2026-12-07T10:00:00+00:00",
            "updated_at": "2026-12-07T10:01:00+00:00",
            "status": RecordStatus.UNKNOWN,
            "provenance_ids": (),
        }
        values.update(changes)
        return UniversalRecord(**values)

    def test_valid_record(self):
        self.assertEqual(
            self.make_record().record_type,
            RecordType.CLAIM,
        )

    def test_unknown_is_preserved(self):
        self.assertEqual(
            self.make_record().status,
            RecordStatus.UNKNOWN,
        )

    def test_invalid_identifier(self):
        with self.assertRaisesRegex(ValueError, "INVALID_RECORD_ID"):
            self.make_record(record_id=" ")

    def test_invalid_record_type(self):
        with self.assertRaisesRegex(ValueError, "INVALID_RECORD_TYPE"):
            self.make_record(record_type="CLAIM")

    def test_unsupported_schema(self):
        with self.assertRaisesRegex(
            ValueError, "UNSUPPORTED_SCHEMA_VERSION"
        ):
            self.make_record(schema_version="99.0")

    def test_timezone_is_required(self):
        with self.assertRaisesRegex(ValueError, "INVALID_CREATED_AT"):
            self.make_record(created_at="2026-12-07T10:00:00")

    def test_updated_cannot_precede_created(self):
        with self.assertRaisesRegex(
            ValueError, "UPDATED_BEFORE_CREATED"
        ):
            self.make_record(
                updated_at="2026-12-07T09:00:00+00:00"
            )

    def test_duplicate_provenance_rejected(self):
        with self.assertRaisesRegex(
            ValueError, "DUPLICATE_PROVENANCE_ID"
        ):
            self.make_record(
                provenance_ids=("source-1", "source-1")
            )


if __name__ == "__main__":
    unittest.main()
