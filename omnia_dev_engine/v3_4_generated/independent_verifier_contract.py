"""Contract definitions for independent verification gate (no self-verification)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class EvidenceItem:
    artifact_path: str
    expected_sha256: str
    role: str  # e.g., "module", "unit_test", "build_report"


@dataclass(frozen=True)
class VerificationRequest:
    build_id: str
    builder_version: str
    evidence_items: tuple[EvidenceItem, ...]
    isolated_test_log_path: str
    requested_by: str


@dataclass(frozen=True)
class VerificationDecision:
    build_id: str
    verifier_id: str
    status: str  # "PENDING_INDEPENDENT_REVIEW" | "REJECTED" | "VERIFIED_BY_EXTERNAL_AUTHORITY"
    verified: bool = False
    reasons: tuple[str, ...] = field(default_factory=tuple)


class IndependentVerifierProtocol(Protocol):
    """External authority interface required before any artifact can be marked verified."""

    def evaluate(self, request: VerificationRequest) -> VerificationDecision:
        ...


def default_unverified_decision(build_id: str, reason: str = "Awaiting independent verification") -> VerificationDecision:
    """Default safe decision that never self-verifies builder output."""
    return VerificationDecision(
        build_id=build_id,
        verifier_id="NONE",
        status="PENDING_INDEPENDENT_REVIEW",
        verified=False,
        reasons=(reason,),
    )
