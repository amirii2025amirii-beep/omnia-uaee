from __future__ import annotations

from dataclasses import dataclass, field

from omnia_dev_engine.trust_core_v1.universal_data_model import Evidence, _require_non_empty, _require_timestamp


@dataclass(frozen=True)
class EvidenceStatusRecord:
    evidence_id: str
    recorded_at: str
    integrity_status: str
    verification_status: str
    note: str = ""

    def __post_init__(self) -> None:
        _require_non_empty(self.evidence_id, "evidence_id")
        _require_timestamp(self.recorded_at, "recorded_at")
        _require_non_empty(self.integrity_status, "integrity_status")
        _require_non_empty(self.verification_status, "verification_status")


@dataclass
class EvidenceRegistry:
    """Additive registry for evidence records, integrity digests, and temporal validity."""

    _evidence: dict[str, Evidence] = field(default_factory=dict)
    _history: dict[str, list[EvidenceStatusRecord]] = field(default_factory=dict)

    def register_evidence(self, evidence: Evidence, note: str = "EVIDENCE_RECORDED") -> Evidence:
        if evidence.evidence_id in self._evidence:
            raise ValueError(f"Evidence already registered: {evidence.evidence_id}")
        if evidence.verification_status == "VERIFIED":
            raise ValueError("Cannot register evidence as VERIFIED without external attestation")
        self._evidence[evidence.evidence_id] = evidence
        self._history[evidence.evidence_id] = [
            EvidenceStatusRecord(
                evidence_id=evidence.evidence_id,
                recorded_at=evidence.collected_at,
                integrity_status=evidence.integrity_status,
                verification_status=evidence.verification_status,
                note=note,
            )
        ]
        return evidence

    def update_status(
        self,
        evidence_id: str,
        recorded_at: str,
        integrity_status: str | None = None,
        verification_status: str | None = None,
        has_external_attestation: bool = False,
        note: str = "STATUS_UPDATED",
    ) -> Evidence:
        _require_timestamp(recorded_at, "recorded_at")
        current = self.get_evidence(evidence_id)
        next_integrity = integrity_status.strip() if integrity_status else current.integrity_status
        next_ver = verification_status.strip() if verification_status else current.verification_status

        if next_ver == "VERIFIED" and not has_external_attestation:
            raise ValueError("VERIFIED status on evidence requires external attestation")

        updated = Evidence(
            evidence_id=current.evidence_id,
            evidence_type=current.evidence_type,
            content_hash=current.content_hash,
            source_id=current.source_id,
            claim_id=current.claim_id,
            observed_at=current.observed_at,
            collected_at=current.collected_at,
            schema_version=current.schema_version,
            valid_from=current.valid_from,
            valid_until=current.valid_until,
            provenance_id=current.provenance_id,
            integrity_status=next_integrity,
            verification_status=next_ver,
            metadata={**current.metadata, "last_updated_at": recorded_at},
        )
        self._evidence[evidence_id] = updated
        self._history.setdefault(evidence_id, []).append(
            EvidenceStatusRecord(
                evidence_id=evidence_id,
                recorded_at=recorded_at,
                integrity_status=next_integrity,
                verification_status=next_ver,
                note=note,
            )
        )
        return updated

    def is_expired_at(self, evidence_id: str, check_timestamp: str) -> bool:
        _require_timestamp(check_timestamp, "check_timestamp")
        ev = self.get_evidence(evidence_id)
        if ev.valid_until is None:
            return False
        return check_timestamp > ev.valid_until

    def get_evidence(self, evidence_id: str) -> Evidence:
        if evidence_id not in self._evidence:
            raise KeyError(f"Unknown evidence_id: {evidence_id}")
        return self._evidence[evidence_id]

    def by_claim(self, claim_id: str) -> tuple[Evidence, ...]:
        return tuple(e for e in self._evidence.values() if e.claim_id == claim_id)

    def by_source(self, source_id: str) -> tuple[Evidence, ...]:
        return tuple(e for e in self._evidence.values() if e.source_id == source_id)

    def history(self, evidence_id: str) -> tuple[EvidenceStatusRecord, ...]:
        if evidence_id not in self._history:
            raise KeyError(f"Unknown evidence_id: {evidence_id}")
        return tuple(self._history[evidence_id])
