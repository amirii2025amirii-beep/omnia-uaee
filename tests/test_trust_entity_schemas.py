# DEPRECATED (OMNIA queue step 055, Phase 94M Phase 2, 2026-12-29):
# jarvis-legacy tree test - kept as-is per docs/OMNIA_LEGACY_TREE_DISPOSITION_20261229.md.
# Gradual merge into omnia_dev_engine is planned (queue step 056). Do NOT extend this file.
import unittest

from jarvis.trust.entity_schemas import (
    DEFINITIONS,
    EntityType,
    SchemaError,
    supported_entity_types,
    validate_entity,
)


class TestEntitySchemaRegistry(unittest.TestCase):

    def test_all_thirteen_entity_types_registered(self):
        self.assertEqual(len(EntityType), 13)
        self.assertEqual(len(DEFINITIONS), 13)
        self.assertEqual(set(supported_entity_types()), set(EntityType))

    def test_every_definition_has_required_fields(self):
        for entity_type, definition in DEFINITIONS.items():
            with self.subTest(entity_type=entity_type):
                self.assertEqual(definition.entity_type, entity_type)
                self.assertTrue(definition.required_fields)

    def test_valid_source_with_unknown_status_is_preserved(self):
        source = {
            "entity_id": "entity-source-001",
            "entity_type": "SOURCE",
            "schema_version": "1.0",
            "created_at": "2026-12-07T10:00:00+00:00",
            "updated_at": "2026-12-07T10:00:00+00:00",
            "status": "UNKNOWN",
            "provenance": [],
            "source_id": "source-001",
            "source_type": "DOCUMENT",
            "locator": "local://document-001",
        }

        result = validate_entity(source)

        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["source_id"], "source-001")

    def test_missing_common_field_is_rejected(self):
        with self.assertRaisesRegex(SchemaError, "MISSING_FIELD:provenance"):
            validate_entity({
                "entity_id": "entity-001",
                "entity_type": "SOURCE",
                "schema_version": "1.0",
                "created_at": "2026-12-07T10:00:00+00:00",
                "updated_at": "2026-12-07T10:00:00+00:00",
                "status": "UNKNOWN",
            })

    def test_missing_type_specific_field_is_rejected(self):
        source = {
            "entity_id": "entity-source-001",
            "entity_type": "SOURCE",
            "schema_version": "1.0",
            "created_at": "2026-12-07T10:00:00+00:00",
            "updated_at": "2026-12-07T10:00:00+00:00",
            "status": "UNKNOWN",
            "provenance": [],
            "source_id": "source-001",
            "source_type": "DOCUMENT",
        }

        with self.assertRaisesRegex(SchemaError, "MISSING_FIELD:locator"):
            validate_entity(source)

    def test_unknown_entity_type_is_rejected(self):
        data = {
            "entity_id": "entity-001",
            "entity_type": "UNKNOWN_TYPE",
            "schema_version": "1.0",
            "created_at": "2026-12-07T10:00:00+00:00",
            "updated_at": "2026-12-07T10:00:00+00:00",
            "status": "UNKNOWN",
            "provenance": [],
        }

        with self.assertRaisesRegex(SchemaError, "INVALID_ENTITY_TYPE"):
            validate_entity(data)

    def test_invalid_provenance_reference_is_rejected(self):
        source = {
            "entity_id": "entity-source-001",
            "entity_type": "SOURCE",
            "schema_version": "1.0",
            "created_at": "2026-12-07T10:00:00+00:00",
            "updated_at": "2026-12-07T10:00:00+00:00",
            "status": "UNKNOWN",
            "provenance": ["valid-id", ""],
            "source_id": "source-001",
            "source_type": "DOCUMENT",
            "locator": "local://document-001",
        }

        with self.assertRaisesRegex(SchemaError, "INVALID_IDENTIFIER"):
            validate_entity(source)

    def test_invalid_reference_list_is_rejected(self):
        source = {
            "entity_id": "entity-evidence-001",
            "entity_type": "EVIDENCE",
            "schema_version": "1.0",
            "created_at": "2026-12-07T10:00:00+00:00",
            "updated_at": "2026-12-07T10:00:00+00:00",
            "status": "UNKNOWN",
            "provenance": [],
            "evidence_id": "evidence-001",
            "source_id": "source-001",
            "content_digest": "sha256:example",
            "acquisition_timestamp": "2026-12-07T10:00:00+00:00",
            "observation_timestamp": "2026-12-07T10:00:00+00:00",
            "relation_to_claim": "supports",
            "freshness_status": "UNKNOWN",
            "integrity_status": "UNKNOWN",
            "verification_status": "UNKNOWN",
            "provenance_chain": ["valid-id", ""],
        }

        with self.assertRaisesRegex(SchemaError, "INVALID_IDENTIFIER"):
            validate_entity(source)

    def test_claim_text_and_normalized_claim_remain_distinct(self):
        claim = {
            "entity_id": "entity-claim-001",
            "entity_type": "CLAIM",
            "schema_version": "1.0",
            "created_at": "2026-12-07T10:00:00+00:00",
            "updated_at": "2026-12-07T10:00:00+00:00",
            "status": "UNKNOWN",
            "provenance": [],
            "claim_id": "claim-001",
            "claim_text": "Original claim wording",
            "normalized_claim": "normalized claim wording",
            "stance": "unknown",
            "temporal_scope": "2026-12-07",
        }

        result = validate_entity(claim)

        self.assertEqual(result["claim_text"], "Original claim wording")
        self.assertEqual(result["normalized_claim"], "normalized claim wording")

    def test_independence_group_is_not_promoted_to_verification(self):
        source = {
            "entity_id": "entity-source-001",
            "entity_type": "SOURCE",
            "schema_version": "1.0",
            "created_at": "2026-12-07T10:00:00+00:00",
            "updated_at": "2026-12-07T10:00:00+00:00",
            "status": "UNKNOWN",
            "provenance": [],
            "source_id": "source-001",
            "source_type": "DOCUMENT",
            "locator": "local://document-001",
            "independence_group": "group-A",
        }

        result = validate_entity(source)

        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["independence_group"], "group-A")
        self.assertNotIn("verification_status", result)

    def test_authorization_cannot_claim_execution_without_allow(self):
        authorization = {
            "entity_id": "entity-auth-001",
            "entity_type": "AUTHORIZATION",
            "schema_version": "1.0",
            "created_at": "2026-12-07T10:00:00+00:00",
            "updated_at": "2026-12-07T10:00:00+00:00",
            "status": "UNKNOWN",
            "provenance": [],
            "authorization_id": "auth-001",
            "action_id": "action-001",
            "task_id": "task-001",
            "requesting_agent_id": "agent-001",
            "requested_operation": "external.send",
            "policy_decision": "DENY",
            "execution_status": "EXECUTED",
        }

        with self.assertRaisesRegex(
            SchemaError, "EXECUTION_WITHOUT_ALLOW_DECISION"
        ):
            validate_entity(authorization)


    def _valid_source_entity(self):
        return {
            "entity_id": "entity-source-time-001",
            "entity_type": "SOURCE",
            "schema_version": "1.0",
            "created_at": "2026-12-07T10:00:00+00:00",
            "updated_at": "2026-12-07T10:00:00+00:00",
            "status": "UNKNOWN",
            "provenance": [],
            "source_id": "source-time-001",
            "source_type": "DOCUMENT",
            "locator": "local://document-time-001",
        }

    def test_common_timestamps_require_timezone(self):
        source = self._valid_source_entity()
        source["created_at"] = "2026-12-07T10:00:00"

        with self.assertRaisesRegex(SchemaError, "TIMEZONE_REQUIRED:created_at"):
            validate_entity(source)

    def test_updated_timestamp_cannot_precede_created(self):
        source = self._valid_source_entity()
        source["updated_at"] = "2026-12-06T10:00:00+00:00"

        with self.assertRaisesRegex(SchemaError, "UPDATED_BEFORE_CREATED"):
            validate_entity(source)

    def test_invalid_specialized_timestamps_are_rejected(self):
        evidence = {
            "entity_id": "entity-evidence-time-001",
            "entity_type": "EVIDENCE",
            "schema_version": "1.0",
            "created_at": "2026-12-07T10:00:00+00:00",
            "updated_at": "2026-12-07T10:00:00+00:00",
            "status": "UNKNOWN",
            "provenance": [],
            "evidence_id": "evidence-time-001",
            "source_id": "source-time-001",
            "content_digest": "sha256:example",
            "acquisition_timestamp": "not-a-timestamp",
            "observation_timestamp": "2026-12-07T10:00:00+00:00",
            "relation_to_claim": "supports",
            "freshness_status": "UNKNOWN",
            "integrity_status": "UNKNOWN",
            "verification_status": "UNKNOWN",
        }

        with self.assertRaisesRegex(
            SchemaError, "INVALID_TIMESTAMP:acquisition_timestamp"
        ):
            validate_entity(evidence)

    def test_specialized_timestamps_require_timezone(self):
        evidence = {
            "entity_id": "entity-evidence-time-002",
            "entity_type": "EVIDENCE",
            "schema_version": "1.0",
            "created_at": "2026-12-07T10:00:00+00:00",
            "updated_at": "2026-12-07T10:00:00+00:00",
            "status": "UNKNOWN",
            "provenance": [],
            "evidence_id": "evidence-time-002",
            "source_id": "source-time-001",
            "content_digest": "sha256:example",
            "acquisition_timestamp": "2026-12-07T10:00:00+00:00",
            "observation_timestamp": "2026-12-07T10:00:00",
            "relation_to_claim": "supports",
            "freshness_status": "UNKNOWN",
            "integrity_status": "UNKNOWN",
            "verification_status": "UNKNOWN",
        }

        with self.assertRaisesRegex(
            SchemaError, "TIMEZONE_REQUIRED:observation_timestamp"
        ):
            validate_entity(evidence)

    def test_utc_z_timestamp_is_accepted_and_unknown_preserved(self):
        source = self._valid_source_entity()
        source["created_at"] = "2026-12-07T10:00:00Z"
        source["updated_at"] = "2026-12-07T10:00:00Z"

        result = validate_entity(source)
        self.assertEqual(result["status"], "UNKNOWN")


if __name__ == "__main__":
    unittest.main()
