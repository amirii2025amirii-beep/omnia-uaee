from __future__ import annotations

from dataclasses import dataclass, field

from omnia_dev_engine.trust_core_v1.universal_data_model import (
    ALLOWED_CLAIM_STATES,
    Claim,
    _require_non_empty,
    _require_timestamp,
)


@dataclass(frozen=True)
class ClaimStateRecord:
    claim_id: str
    recorded_at: str
    status: str
    supporting_agents: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    reason: str = ""

    def __post_init__(self) -> None:
        _require_non_empty(self.claim_id, "claim_id")
        _require_timestamp(self.recorded_at, "recorded_at")
        if self.status not in ALLOWED_CLAIM_STATES:
            raise ValueError(f"Invalid claim status: {self.status}")


@dataclass
class ClaimEngine:
    """Additive registry and state machine for claims without model-consensus shortcuts."""

    _claims: dict[str, Claim] = field(default_factory=dict)
    _history: dict[str, list[ClaimStateRecord]] = field(default_factory=dict)
    _relations: list[tuple[str, str, str]] = field(default_factory=list)

    def register_claim(self, claim: Claim, reason: str = "CLAIM_REGISTERED") -> Claim:
        if claim.claim_id in self._claims:
            raise ValueError(f"Claim already registered: {claim.claim_id}")
        # Never allow VERIFIED on initial registration without independent verification attestation.
        if claim.status == "VERIFIED":
            raise ValueError("Cannot register claim directly as VERIFIED without external attestation")
        self._claims[claim.claim_id] = claim
        self._history[claim.claim_id] = [
            ClaimStateRecord(
                claim_id=claim.claim_id,
                recorded_at=claim.created_at,
                status=claim.status,
                supporting_agents=(claim.agent_id,),
                evidence_ids=claim.evidence_ids,
                reason=reason,
            )
        ]
        return claim

    def link_relation(self, source_claim_id: str, relation: str, target_claim_id: str) -> None:
        _require_non_empty(source_claim_id, "source_claim_id")
        _require_non_empty(relation, "relation")
        _require_non_empty(target_claim_id, "target_claim_id")
        self.get_claim(source_claim_id)
        self.get_claim(target_claim_id)
        edge = (source_claim_id, relation.strip(), target_claim_id)
        if edge not in self._relations:
            self._relations.append(edge)

    def transition_status(
        self,
        claim_id: str,
        recorded_at: str,
        next_status: str,
        evidence_ids: tuple[str, ...] | None = None,
        source_ids: tuple[str, ...] | None = None,
        supporting_agents: tuple[str, ...] = (),
        has_external_attestation: bool = False,
        reason: str = "STATE_UPDATE",
    ) -> Claim:
        _require_timestamp(recorded_at, "recorded_at")
        if next_status not in ALLOWED_CLAIM_STATES:
            raise ValueError(f"Invalid claim status: {next_status}")
        current = self.get_claim(claim_id)
        merged_ev = evidence_ids if evidence_ids is not None else current.evidence_ids
        merged_src = source_ids if source_ids is not None else current.source_ids

        # Model agreement alone can never yield VERIFIED, nor can empty evidence yield SUPPORTED/VERIFIED.
        if next_status == "VERIFIED" and (not has_external_attestation or not merged_ev):
            raise ValueError("VERIFIED requires non-empty evidence and explicit external attestation")
        if next_status == "SUPPORTED" and not merged_ev:
            raise ValueError("SUPPORTED requires at least one linked evidence_id")

        updated = Claim(
            claim_id=current.claim_id,
            claim_text=current.claim_text,
            task_id=current.task_id,
            agent_id=current.agent_id,
            created_at=current.created_at,
            schema_version=current.schema_version,
            claim_type=current.claim_type,
            parent_claim_id=current.parent_claim_id,
            source_ids=merged_src,
            evidence_ids=merged_ev,
            temporal_scope=current.temporal_scope,
            status=next_status,
            metadata={
                **current.metadata,
                "last_status_at": recorded_at,
                "supporting_agent_count_observed": len(set((current.agent_id,) + supporting_agents)),
            },
        )
        self._claims[claim_id] = updated
        agents_tuple = tuple(dict.fromkeys((current.agent_id,) + supporting_agents))
        self._history.setdefault(claim_id, []).append(
            ClaimStateRecord(
                claim_id=claim_id,
                recorded_at=recorded_at,
                status=next_status,
                supporting_agents=agents_tuple,
                evidence_ids=merged_ev,
                reason=reason,
            )
        )
        return updated

    def get_claim(self, claim_id: str) -> Claim:
        if claim_id not in self._claims:
            raise KeyError(f"Unknown claim_id: {claim_id}")
        return self._claims[claim_id]

    def history(self, claim_id: str) -> tuple[ClaimStateRecord, ...]:
        if claim_id not in self._history:
            raise KeyError(f"Unknown claim_id: {claim_id}")
        return tuple(self._history[claim_id])

    def relations(self) -> tuple[tuple[str, str, str], ...]:
        return tuple(self._relations)
