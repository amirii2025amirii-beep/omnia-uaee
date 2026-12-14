from __future__ import annotations

from dataclasses import dataclass, field

from omnia_dev_engine.trust_core_v1.claim_engine import ClaimEngine
from omnia_dev_engine.trust_core_v1.evidence_registry import EvidenceRegistry
from omnia_dev_engine.trust_core_v1.universal_data_model import _require_non_empty, _require_timestamp


@dataclass(frozen=True)
class ContradictionRecord:
    conflict_id: str
    conflict_type: str
    left_id: str
    right_id: str
    detected_at: str
    summary: str

    def __post_init__(self) -> None:
        _require_non_empty(self.conflict_id, "conflict_id")
        _require_non_empty(self.conflict_type, "conflict_type")
        _require_non_empty(self.left_id, "left_id")
        _require_non_empty(self.right_id, "right_id")
        _require_timestamp(self.detected_at, "detected_at")
        _require_non_empty(self.summary, "summary")


@dataclass
class ContradictionDetector:
    """Detects and preserves claim, evidence, and temporal conflicts without silently dropping them."""

    claim_engine: ClaimEngine
    evidence_registry: EvidenceRegistry
    _conflicts: dict[str, ContradictionRecord] = field(default_factory=dict)

    def record_conflict(
        self,
        conflict_id: str,
        conflict_type: str,
        left_id: str,
        right_id: str,
        detected_at: str,
        summary: str,
    ) -> ContradictionRecord:
        rec = ContradictionRecord(
            conflict_id=conflict_id,
            conflict_type=conflict_type,
            left_id=left_id,
            right_id=right_id,
            detected_at=detected_at,
            summary=summary,
        )
        if rec.conflict_id in self._conflicts:
            raise ValueError(f"Duplicate conflict_id: {rec.conflict_id}")
        self._conflicts[rec.conflict_id] = rec
        if conflict_type.strip().upper().startswith("CLAIM"):
            self.claim_engine.link_relation(left_id, "CONTRADICTS", right_id)
        return rec

    def scan_evidence_digest_conflicts(self, detected_at: str) -> list[ContradictionRecord]:
        _require_timestamp(detected_at, "detected_at")
        by_claim: dict[str, list[str]] = {}
        for ev in self.evidence_registry._evidence.values():
            by_claim.setdefault(ev.claim_id, []).append(ev.evidence_id)

        found: list[ContradictionRecord] = []
        for claim_id, ev_ids in sorted(by_claim.items()):
            digests = {self.evidence_registry.get_evidence(eid).content_hash for eid in ev_ids}
            if len(digests) > 1 and len(ev_ids) >= 2:
                cid = f"ev-conflict-{claim_id}-{ev_ids[0]}-{ev_ids[1]}"
                if cid not in self._conflicts:
                    rec = self.record_conflict(
                        conflict_id=cid,
                        conflict_type="EVIDENCE_DIGEST_CONFLICT",
                        left_id=ev_ids[0],
                        right_id=ev_ids[1],
                        detected_at=detected_at,
                        summary=f"Conflicting evidence digests attached to claim {claim_id}",
                    )
                    found.append(rec)
        return found

    def list_conflicts(self) -> tuple[ContradictionRecord, ...]:
        return tuple(self._conflicts.values())
