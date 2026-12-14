from dataclasses import dataclass
from datetime import datetime
from enum import Enum


SCHEMA_VERSION = "1.0"


class RecordType(str, Enum):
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


class RecordStatus(str, Enum):
    UNKNOWN = "UNKNOWN"
    OBSERVED = "OBSERVED"
    SUPPORTED = "SUPPORTED"
    VERIFIED = "VERIFIED"
    AUTHORIZED = "AUTHORIZED"
    EXECUTED = "EXECUTED"
    RECORDED = "RECORDED"
    AUDITED = "AUDITED"
    STALE = "STALE"
    CONTRADICTED = "CONTRADICTED"
    REVOKED = "REVOKED"


def _validate_identifier(value, error_code):
    if (
        not isinstance(value, str)
        or not value
        or value != value.strip()
        or any(ord(char) < 32 for char in value)
    ):
        raise ValueError(error_code)


def _parse_timestamp(value, error_code):
    if not isinstance(value, str) or not value:
        raise ValueError(error_code)

    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(error_code) from None

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(error_code)

    return parsed


@dataclass(frozen=True)
class UniversalRecord:
    record_id: str
    record_type: RecordType
    schema_version: str
    created_at: str
    updated_at: str
    status: RecordStatus
    provenance_ids: tuple = ()

    def __post_init__(self):
        _validate_identifier(self.record_id, "INVALID_RECORD_ID")

        if not isinstance(self.record_type, RecordType):
            raise ValueError("INVALID_RECORD_TYPE")

        if self.schema_version != SCHEMA_VERSION:
            raise ValueError("UNSUPPORTED_SCHEMA_VERSION")

        if not isinstance(self.status, RecordStatus):
            raise ValueError("INVALID_RECORD_STATUS")

        created = _parse_timestamp(
            self.created_at, "INVALID_CREATED_AT"
        )
        updated = _parse_timestamp(
            self.updated_at, "INVALID_UPDATED_AT"
        )

        if updated < created:
            raise ValueError("UPDATED_BEFORE_CREATED")

        if not isinstance(self.provenance_ids, tuple):
            raise ValueError("INVALID_PROVENANCE")

        for item in self.provenance_ids:
            _validate_identifier(item, "INVALID_PROVENANCE_ID")

        if len(set(self.provenance_ids)) != len(
            self.provenance_ids
        ):
            raise ValueError("DUPLICATE_PROVENANCE_ID")
