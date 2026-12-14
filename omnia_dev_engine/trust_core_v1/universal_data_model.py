from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
from typing import Any

ALLOWED_CLAIM_STATES: tuple[str, ...] = (
    "UNKNOWN",
    "OBSERVED",
    "SUPPORTED",
    "CONTRADICTED",
    "CONFLICTED",
    "VERIFIED",
    "STALE",
    "REVOKED",
)

ALLOWED_AUTHORIZATION_STATES: tuple[str, ...] = (
    "NOT_AUTHORIZED",
    "PENDING_APPROVAL",
    "AUTHORIZED",
    "DENIED",
)

ALLOWED_EXECUTION_STATES: tuple[str, ...] = (
    "NOT_EXECUTED",
    "PREPARED",
    "IN_FLIGHT",
    "COMPLETED",
    "FAILED",
    "HALTED",
)


def _require_non_empty(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value.strip()


def _require_timestamp(ts: str, field_name: str) -> str:
    val = _require_non_empty(ts, field_name)
    if "T" not in val and "-" not in val and not val.isdigit():
        raise ValueError(f"{field_name} must be a valid timestamp string")
    return val


def canonical_digest(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True)
class Agent:
    agent_id: str
    agent_name: str
    provider: str
    model: str
    model_version: str
    created_at: str
    schema_version: str = "1.0.0"
    capabilities: tuple[str, ...] = ()
    permissions: tuple[str, ...] = ()
    delegation_scope: str = "RESTRICTED"
    status: str = "ACTIVE"
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _require_non_empty(self.agent_id, "agent_id")
        _require_non_empty(self.agent_name, "agent_name")
        _require_non_empty(self.provider, "provider")
        _require_non_empty(self.model, "model")
        _require_non_empty(self.model_version, "model_version")
        _require_timestamp(self.created_at, "created_at")


@dataclass(frozen=True)
class Model:
    model_id: str
    provider: str
    name: str
    version: str
    registered_at: str
    schema_version: str = "1.0.0"
    paradigm: str = "CLASSICAL_NEURAL"
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _require_non_empty(self.model_id, "model_id")
        _require_non_empty(self.provider, "provider")
        _require_non_empty(self.name, "name")
        _require_non_empty(self.version, "version")
        _require_timestamp(self.registered_at, "registered_at")


@dataclass(frozen=True)
class Task:
    task_id: str
    objective: str
    created_at: str
    schema_version: str = "1.0.0"
    parent_task_id: str | None = None
    assigned_agent_id: str | None = None
    status: str = "CREATED"
    checkpoint_ref: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _require_non_empty(self.task_id, "task_id")
        _require_non_empty(self.objective, "objective")
        _require_timestamp(self.created_at, "created_at")


@dataclass(frozen=True)
class Action:
    action_id: str
    task_id: str
    agent_id: str
    action_type: str
    created_at: str
    schema_version: str = "1.0.0"
    authorization_id: str | None = None
    execution_status: str = "NOT_EXECUTED"
    input_digest: str | None = None
    output_digest: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _require_non_empty(self.action_id, "action_id")
        _require_non_empty(self.task_id, "task_id")
        _require_non_empty(self.agent_id, "agent_id")
        _require_non_empty(self.action_type, "action_type")
        _require_timestamp(self.created_at, "created_at")
        if self.execution_status not in ALLOWED_EXECUTION_STATES:
            raise ValueError(f"Invalid execution_status: {self.execution_status}")


@dataclass(frozen=True)
class Source:
    source_id: str
    source_type: str
    locator: str
    acquired_at: str
    content_hash: str
    schema_version: str = "1.0.0"
    version: str = "1"
    status: str = "OBSERVED"
    provenance_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _require_non_empty(self.source_id, "source_id")
        _require_non_empty(self.source_type, "source_type")
        _require_non_empty(self.locator, "locator")
        _require_timestamp(self.acquired_at, "acquired_at")
        _require_non_empty(self.content_hash, "content_hash")


@dataclass(frozen=True)
class Claim:
    claim_id: str
    claim_text: str
    task_id: str
    agent_id: str
    created_at: str
    schema_version: str = "1.0.0"
    claim_type: str = "ASSERTION"
    parent_claim_id: str | None = None
    source_ids: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()
    temporal_scope: str = "UNBOUNDED"
    status: str = "UNKNOWN"
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _require_non_empty(self.claim_id, "claim_id")
        _require_non_empty(self.claim_text, "claim_text")
        _require_non_empty(self.task_id, "task_id")
        _require_non_empty(self.agent_id, "agent_id")
        _require_timestamp(self.created_at, "created_at")
        if self.status not in ALLOWED_CLAIM_STATES:
            raise ValueError(f"Invalid claim status: {self.status}")


@dataclass(frozen=True)
class Evidence:
    evidence_id: str
    evidence_type: str
    content_hash: str
    source_id: str
    claim_id: str
    observed_at: str
    collected_at: str
    schema_version: str = "1.0.0"
    valid_from: str | None = None
    valid_until: str | None = None
    provenance_id: str | None = None
    integrity_status: str = "HASH_RECORDED"
    verification_status: str = "UNKNOWN"
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _require_non_empty(self.evidence_id, "evidence_id")
        _require_non_empty(self.evidence_type, "evidence_type")
        _require_non_empty(self.content_hash, "content_hash")
        _require_non_empty(self.source_id, "source_id")
        _require_non_empty(self.claim_id, "claim_id")
        _require_timestamp(self.observed_at, "observed_at")
        _require_timestamp(self.collected_at, "collected_at")


@dataclass(frozen=True)
class Dependency:
    dependency_id: str
    source_entity_id: str
    target_entity_id: str
    relation_type: str
    created_at: str
    schema_version: str = "1.0.0"
    independence_state: str = "UNKNOWN"
    evidence_refs: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _require_non_empty(self.dependency_id, "dependency_id")
        _require_non_empty(self.source_entity_id, "source_entity_id")
        _require_non_empty(self.target_entity_id, "target_entity_id")
        _require_non_empty(self.relation_type, "relation_type")
        _require_timestamp(self.created_at, "created_at")


@dataclass(frozen=True)
class Authorization:
    authorization_id: str
    action_id: str
    subject_id: str
    decided_at: str
    schema_version: str = "1.0.0"
    decision: str = "NOT_AUTHORIZED"
    policy_ref: str = "DEFAULT_DENY"
    approver_id: str | None = None
    reason: str = "AWAITING_POLICY_EVALUATION"
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _require_non_empty(self.authorization_id, "authorization_id")
        _require_non_empty(self.action_id, "action_id")
        _require_non_empty(self.subject_id, "subject_id")
        _require_timestamp(self.decided_at, "decided_at")
        if self.decision not in ALLOWED_AUTHORIZATION_STATES:
            raise ValueError(f"Invalid authorization decision: {self.decision}")


@dataclass(frozen=True)
class Verification:
    verification_id: str
    target_id: str
    verifier_id: str
    evaluated_at: str
    schema_version: str = "1.0.0"
    status: str = "UNKNOWN"
    verified: bool = False
    reasons: tuple[str, ...] = ("AWAITING_EXTERNAL_ATTESTATION",)
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _require_non_empty(self.verification_id, "verification_id")
        _require_non_empty(self.target_id, "target_id")
        _require_non_empty(self.verifier_id, "verifier_id")
        _require_timestamp(self.evaluated_at, "evaluated_at")
        # External attestation is required before any verified=True claim is ever permitted.
        if self.verified and self.verifier_id.strip().upper().startswith(("BUILDER", "SELF", "NONE")):
            raise ValueError("Self-verification or unattributed verifier cannot set verified=True")


@dataclass(frozen=True)
class Execution:
    execution_id: str
    action_id: str
    task_id: str
    started_at: str
    schema_version: str = "1.0.0"
    status: str = "NOT_EXECUTED"
    finished_at: str | None = None
    output_hash: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _require_non_empty(self.execution_id, "execution_id")
        _require_non_empty(self.action_id, "action_id")
        _require_non_empty(self.task_id, "task_id")
        _require_timestamp(self.started_at, "started_at")
        if self.status not in ALLOWED_EXECUTION_STATES:
            raise ValueError(f"Invalid execution status: {self.status}")


@dataclass(frozen=True)
class AuditEvent:
    event_id: str
    event_type: str
    entity_id: str
    occurred_at: str
    schema_version: str = "1.0.0"
    prev_hash: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)
    event_hash: str = field(init=False)

    def __post_init__(self) -> None:
        _require_non_empty(self.event_id, "event_id")
        _require_non_empty(self.event_type, "event_type")
        _require_non_empty(self.entity_id, "entity_id")
        _require_timestamp(self.occurred_at, "occurred_at")
        digest_input = {
            "event_id": self.event_id,
            "event_type": self.event_type,
            "entity_id": self.entity_id,
            "occurred_at": self.occurred_at,
            "schema_version": self.schema_version,
            "prev_hash": self.prev_hash,
            "payload": self.payload,
        }
        object.__setattr__(self, "event_hash", canonical_digest(digest_input))


@dataclass(frozen=True)
class EvidenceReceipt:
    receipt_id: str
    task_id: str
    agent_id: str
    created_at: str
    schema_version: str = "1.0.0"
    claim_ids: tuple[str, ...] = ()
    source_ids: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()
    dependency_ids: tuple[str, ...] = ()
    action_ids: tuple[str, ...] = ()
    authorization_status: str = "NOT_AUTHORIZED"
    execution_status: str = "NOT_EXECUTED"
    validation_status: str = "UNKNOWN"
    independently_verified: bool = False
    final_state: str = "UNKNOWN"
    content_hash: str = field(init=False)

    def __post_init__(self) -> None:
        _require_non_empty(self.receipt_id, "receipt_id")
        _require_non_empty(self.task_id, "task_id")
        _require_non_empty(self.agent_id, "agent_id")
        _require_timestamp(self.created_at, "created_at")
        if self.independently_verified and self.validation_status != "VERIFIED":
            raise ValueError("independently_verified=True requires validation_status='VERIFIED'")
        digest_input = {
            "receipt_id": self.receipt_id,
            "task_id": self.task_id,
            "agent_id": self.agent_id,
            "created_at": self.created_at,
            "schema_version": self.schema_version,
            "claim_ids": list(self.claim_ids),
            "source_ids": list(self.source_ids),
            "evidence_ids": list(self.evidence_ids),
            "dependency_ids": list(self.dependency_ids),
            "action_ids": list(self.action_ids),
            "authorization_status": self.authorization_status,
            "execution_status": self.execution_status,
            "validation_status": self.validation_status,
            "independently_verified": self.independently_verified,
            "final_state": self.final_state,
        }
        object.__setattr__(self, "content_hash", canonical_digest(digest_input))
