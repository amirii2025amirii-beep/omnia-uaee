from __future__ import annotations

from dataclasses import dataclass, field

from omnia_dev_engine.trust_core_v1.universal_data_model import (
    _require_non_empty,
    _require_timestamp,
    canonical_digest,
)

ALLOWED_PROVENANCE_STAGES: tuple[str, ...] = (
    "SOURCE",
    "AGENT",
    "MODEL",
    "CLAIM",
    "EVIDENCE",
    "VALIDATION",
    "RESULT",
)


@dataclass(frozen=True)
class ProvenanceHop:
    hop_id: str
    chain_id: str
    stage: str
    actor_or_entity_id: str
    recorded_at: str
    input_digest: str
    output_digest: str
    parent_hop_id: str | None = None
    transformation_note: str = ""
    hop_hash: str = field(init=False)

    def __post_init__(self) -> None:
        _require_non_empty(self.hop_id, "hop_id")
        _require_non_empty(self.chain_id, "chain_id")
        _require_non_empty(self.stage, "stage")
        if self.stage not in ALLOWED_PROVENANCE_STAGES:
            raise ValueError(f"Invalid provenance stage: {self.stage}")
        _require_non_empty(self.actor_or_entity_id, "actor_or_entity_id")
        _require_timestamp(self.recorded_at, "recorded_at")
        _require_non_empty(self.input_digest, "input_digest")
        _require_non_empty(self.output_digest, "output_digest")
        digest_payload = {
            "hop_id": self.hop_id,
            "chain_id": self.chain_id,
            "stage": self.stage,
            "actor_or_entity_id": self.actor_or_entity_id,
            "recorded_at": self.recorded_at,
            "input_digest": self.input_digest,
            "output_digest": self.output_digest,
            "parent_hop_id": self.parent_hop_id,
            "transformation_note": self.transformation_note,
        }
        object.__setattr__(self, "hop_hash", canonical_digest(digest_payload))


@dataclass
class ProvenanceEngine:
    """Additive tracker for reconstructable provenance chains from origin to result."""

    _chains: dict[str, list[ProvenanceHop]] = field(default_factory=dict)

    def append_hop(self, hop: ProvenanceHop) -> ProvenanceHop:
        existing = self._chains.setdefault(hop.chain_id, [])
        if any(existing_hop.hop_id == hop.hop_id for existing_hop in existing):
            raise ValueError(f"Duplicate hop_id in chain {hop.chain_id}: {hop.hop_id}")
        if hop.parent_hop_id is not None and not any(h.hop_id == hop.parent_hop_id for h in existing):
            raise KeyError(f"Parent hop not found in chain {hop.chain_id}: {hop.parent_hop_id}")
        existing.append(hop)
        return hop

    def chain(self, chain_id: str) -> tuple[ProvenanceHop, ...]:
        if chain_id not in self._chains:
            raise KeyError(f"Unknown provenance chain_id: {chain_id}")
        return tuple(self._chains[chain_id])

    def trace_origin(self, chain_id: str) -> ProvenanceHop:
        hops = self.chain(chain_id)
        return hops[0]

    def has_unknown_origin(self, chain_id: str) -> bool:
        origin = self.trace_origin(chain_id)
        return origin.stage != "SOURCE" or origin.actor_or_entity_id.strip().upper().startswith("UNKNOWN")

    def verify_digest_continuity(self, chain_id: str) -> bool:
        hops = self.chain(chain_id)
        for prev, curr in zip(hops, hops[1:]):
            if curr.input_digest != prev.output_digest:
                return False
        return True
