"""OMNIA Trust Core v1 — Universal Entity Schema Registry."""

from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping
from datetime import datetime


class EntityType(str, Enum):
    AGENT = "AGENT"
    MODEL = "MODEL"
    TASK = "TASK"
    ACTION = "ACTION"
    SOURCE = "SOURCE"
    CLAIM = "CLAIM"
    EVIDENCE = "EVIDENCE"
    DEPENDENCY = "DEPENDENCY"
    AUTHORIZATION = "AUTHORIZATION"
    VERIFICATION = "VERIFICATION"
    EXECUTION = "EXECUTION"
    AUDIT_EVENT = "AUDIT_EVENT"
    EVIDENCE_RECEIPT = "EVIDENCE_RECEIPT"


class SchemaError(ValueError):
    """Raised when an entity does not satisfy its schema."""


@dataclass(frozen=True)
class EntityDefinition:
    entity_type: EntityType
    required_fields: tuple[str, ...]
    reference_fields: tuple[str, ...] = ()


COMMON_REQUIRED = (
    "entity_id",
    "entity_type",
    "schema_version",
    "created_at",
    "updated_at",
    "status",
    "provenance",
)


DEFINITIONS = {
    EntityType.AGENT: EntityDefinition(
        EntityType.AGENT,
        ("agent_id", "role", "runtime_environment", "capabilities"),
        ("execution_provenance",),
    ),
    EntityType.MODEL: EntityDefinition(
        EntityType.MODEL,
        ("provider_id", "model_id", "model_version",
         "runtime_environment", "capabilities"),
    ),
    EntityType.TASK: EntityDefinition(
        EntityType.TASK,
        ("task_id", "objective", "requesting_agent_id", "state"),
        ("requesting_agent_id",),
    ),
    EntityType.ACTION: EntityDefinition(
        EntityType.ACTION,
        ("action_id", "task_id", "requesting_agent_id",
         "requested_operation", "policy_decision", "execution_status"),
        ("task_id", "requesting_agent_id"),
    ),
    EntityType.SOURCE: EntityDefinition(
        EntityType.SOURCE,
        ("source_id", "source_type", "locator"),
    ),
    EntityType.CLAIM: EntityDefinition(
        EntityType.CLAIM,
        ("claim_id", "claim_text", "normalized_claim",
         "stance", "temporal_scope"),
        ("claimant_agent_id", "originating_model_id",
         "evidence_references", "source_references"),
    ),
    EntityType.EVIDENCE: EntityDefinition(
        EntityType.EVIDENCE,
        ("evidence_id", "source_id", "content_digest",
         "acquisition_timestamp", "observation_timestamp",
         "relation_to_claim", "freshness_status",
         "integrity_status", "verification_status"),
        ("source_id", "provenance_chain", "claim_id"),
    ),
    EntityType.DEPENDENCY: EntityDefinition(
        EntityType.DEPENDENCY,
        ("dependency_id", "source_id", "depends_on_source_id",
         "relationship"),
        ("source_id", "depends_on_source_id"),
    ),
    EntityType.AUTHORIZATION: EntityDefinition(
        EntityType.AUTHORIZATION,
        ("authorization_id", "action_id", "task_id",
         "requesting_agent_id", "requested_operation",
         "policy_decision", "execution_status"),
        ("action_id", "task_id", "requesting_agent_id",
         "approval_reference"),
    ),
    EntityType.VERIFICATION: EntityDefinition(
        EntityType.VERIFICATION,
        ("verification_id", "subject_id", "result",
         "validator_id", "verification_timestamp"),
        ("subject_id", "evidence_references"),
    ),
    EntityType.EXECUTION: EntityDefinition(
        EntityType.EXECUTION,
        ("execution_id", "task_id", "action_id",
         "execution_status", "started_at"),
        ("task_id", "action_id", "authorization_id"),
    ),
    EntityType.AUDIT_EVENT: EntityDefinition(
        EntityType.AUDIT_EVENT,
        ("event_id", "actor", "action", "decision",
         "event_timestamp", "details_digest"),
        ("task_id", "entity_references"),
    ),
    EntityType.EVIDENCE_RECEIPT: EntityDefinition(
        EntityType.EVIDENCE_RECEIPT,
        ("receipt_id", "task_id", "final_state", "audit_digest"),
        ("task_id", "participating_agents", "participating_models",
         "actions", "claims", "evidence_references",
         "source_dependencies", "verification_results",
         "authorization_results"),
    ),
}


def _require_identifier(value: Any, field: str) -> None:
    if (
        not isinstance(value, str)
        or not value
        or value != value.strip()
        or any(ord(char) < 32 for char in value)
    ):
        raise SchemaError(f"INVALID_IDENTIFIER:{field}")


def _require_reference(value: Any, field: str) -> None:
    if isinstance(value, str):
        _require_identifier(value, field)
        return

    if isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _require_identifier(item, f"{field}[{index}]")
        return

    raise SchemaError(f"INVALID_REFERENCE:{field}")


TIMESTAMP_FIELDS = (
    "created_at",
    "updated_at",
    "acquisition_timestamp",
    "observation_timestamp",
    "verification_timestamp",
    "started_at",
    "event_timestamp",
)


def _require_timezone_timestamp(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise SchemaError(f"INVALID_TIMESTAMP:{field}")

    normalized = (
        value[:-1] + "+00:00"
        if value.endswith("Z")
        else value
    )

    try:
        parsed = datetime.fromisoformat(normalized)
    except (ValueError, OverflowError):
        raise SchemaError(f"INVALID_TIMESTAMP:{field}") from None

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise SchemaError(f"TIMEZONE_REQUIRED:{field}")

    return parsed


def validate_entity(data: Mapping[str, Any]) -> dict:
    """Validate one entity envelope and its type-specific required fields.

    This validates structure only. It does not establish truth,
    provenance authenticity, source independence, or authorization.
    """
    if not isinstance(data, Mapping):
        raise SchemaError("ENTITY_MUST_BE_MAPPING")

    for field in COMMON_REQUIRED:
        if field not in data:
            raise SchemaError(f"MISSING_FIELD:{field}")

    try:
        entity_type = EntityType(data["entity_type"])
    except (ValueError, TypeError):
        raise SchemaError("INVALID_ENTITY_TYPE") from None

    definition = DEFINITIONS[entity_type]

    for field in definition.required_fields:
        if field not in data or data[field] is None:
            raise SchemaError(f"MISSING_FIELD:{field}")

    _require_identifier(data["entity_id"], "entity_id")

    for field in ("schema_version", "created_at", "updated_at", "status"):
        value = data[field]
        if not isinstance(value, str) or not value:
            raise SchemaError(f"INVALID_FIELD:{field}")

    created = _require_timezone_timestamp(data["created_at"], "created_at")
    updated = _require_timezone_timestamp(data["updated_at"], "updated_at")

    if updated < created:
        raise SchemaError("UPDATED_BEFORE_CREATED")

    for field in TIMESTAMP_FIELDS:
        if field in data and field not in ("created_at", "updated_at"):
            _require_timezone_timestamp(data[field], field)

    if not isinstance(data["provenance"], (list, tuple)):
        raise SchemaError("INVALID_PROVENANCE")

    for index, reference in enumerate(data["provenance"]):
        _require_identifier(reference, f"provenance[{index}]")

    for field in definition.reference_fields:
        if field not in data or data[field] is None:
            continue
        _require_reference(data[field], field)

    for field in definition.required_fields:
        value = data[field]
        if field.endswith("_id") or field in (
            "claim_id", "source_id", "evidence_id",
            "action_id", "task_id", "agent_id",
            "model_id", "authorization_id",
            "verification_id", "execution_id",
            "receipt_id", "dependency_id", "event_id",
        ):
            _require_identifier(value, field)

    # Independence labels are metadata, not proof of independence.
    if "independence_group" in data:
        if not isinstance(data["independence_group"], str):
            raise SchemaError("INVALID_INDEPENDENCE_GROUP")

    # Authorization and execution are distinct records and states.
    if entity_type == EntityType.AUTHORIZATION:
        if data.get("execution_status") == "EXECUTED":
            if data.get("policy_decision") != "ALLOW":
                raise SchemaError("EXECUTION_WITHOUT_ALLOW_DECISION")

    return dict(data)


def get_entity_definition(entity_type: EntityType) -> EntityDefinition:
    if not isinstance(entity_type, EntityType):
        raise SchemaError("INVALID_ENTITY_TYPE")
    return DEFINITIONS[entity_type]


def supported_entity_types() -> tuple[EntityType, ...]:
    return tuple(DEFINITIONS.keys())
