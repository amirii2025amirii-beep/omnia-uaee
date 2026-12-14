from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from omnia_dev_engine.trust_core_v1.universal_data_model import (
    _require_non_empty,
    _require_timestamp,
    canonical_digest,
)


@dataclass(frozen=True)
class SessionContinuitySnapshot:
    session_id: str
    parent_session_id: str | None
    started_at: str
    closed_at: str | None
    open_claim_ids: tuple[str, ...]
    active_goal_ids: tuple[str, ...]
    policy_decision_ids: tuple[str, ...]
    state_summary: dict[str, Any] = field(default_factory=dict)
    snapshot_hash: str = field(init=False)

    def __post_init__(self) -> None:
        _require_non_empty(self.session_id, "session_id")
        _require_timestamp(self.started_at, "started_at")
        if self.closed_at is not None:
            _require_timestamp(self.closed_at, "closed_at")
            if self.closed_at < self.started_at:
                raise ValueError("closed_at cannot be earlier than started_at")
        clean_claims = tuple(dict.fromkeys(c.strip() for c in self.open_claim_ids if c.strip()))
        clean_goals = tuple(dict.fromkeys(g.strip() for g in self.active_goal_ids if g.strip()))
        clean_pol = tuple(dict.fromkeys(p.strip() for p in self.policy_decision_ids if p.strip()))
        object.__setattr__(self, "open_claim_ids", clean_claims)
        object.__setattr__(self, "active_goal_ids", clean_goals)
        object.__setattr__(self, "policy_decision_ids", clean_pol)

        payload = {
            "session_id": self.session_id,
            "parent_session_id": self.parent_session_id,
            "started_at": self.started_at,
            "closed_at": self.closed_at,
            "open_claim_ids": list(clean_claims),
            "active_goal_ids": list(clean_goals),
            "policy_decision_ids": list(clean_pol),
            "state_summary": self.state_summary,
        }
        object.__setattr__(self, "snapshot_hash", canonical_digest(payload))


@dataclass
class CrossSessionContinuityManager:
    """Preserves open claims, active goals, and policy decisions across sequential sessions."""

    _sessions: dict[str, SessionContinuitySnapshot] = field(default_factory=dict)
    _order: list[str] = field(default_factory=list)

    def record_snapshot(self, snapshot: SessionContinuitySnapshot) -> SessionContinuitySnapshot:
        sid = snapshot.session_id.strip()
        if sid in self._sessions:
            raise ValueError(f"Duplicate session_id: {sid}")
        if snapshot.parent_session_id is not None:
            parent_id = snapshot.parent_session_id.strip()
            if parent_id not in self._sessions:
                raise KeyError(f"Unknown parent_session_id: {parent_id}")
        self._sessions[sid] = snapshot
        self._order.append(sid)
        return snapshot

    def resume_from_session(self, previous_session_id: str, new_session_id: str, started_at: str) -> dict[str, Any]:
        prev_id = previous_session_id.strip()
        if prev_id not in self._sessions:
            raise KeyError(f"Unknown previous_session_id: {previous_session_id}")
        prev = self._sessions[prev_id]
        if not self.verify_snapshot_digest(prev_id):
            raise ValueError(f"Snapshot digest integrity check failed for session: {prev_id}")

        resumed = SessionContinuitySnapshot(
            session_id=new_session_id.strip(),
            parent_session_id=prev.session_id,
            started_at=started_at,
            closed_at=None,
            open_claim_ids=prev.open_claim_ids,
            active_goal_ids=prev.active_goal_ids,
            policy_decision_ids=prev.policy_decision_ids,
            state_summary={
                **prev.state_summary,
                "resumed_from": prev.session_id,
                "parent_snapshot_hash": prev.snapshot_hash,
            },
        )
        self.record_snapshot(resumed)
        return {
            "session_id": resumed.session_id,
            "parent_session_id": resumed.parent_session_id,
            "open_claim_ids": list(resumed.open_claim_ids),
            "active_goal_ids": list(resumed.active_goal_ids),
            "policy_decision_ids": list(resumed.policy_decision_ids),
            "snapshot_hash": resumed.snapshot_hash,
            "verified": False,
            "epistemic_state": "UNKNOWN_UNLESS_EXTERNALLY_ATTESTED",
        }

    def verify_snapshot_digest(self, session_id: str) -> bool:
        sid = session_id.strip()
        if sid not in self._sessions:
            raise KeyError(f"Unknown session_id: {session_id}")
        snap = self._sessions[sid]
        recomputed = canonical_digest(
            {
                "session_id": snap.session_id,
                "parent_session_id": snap.parent_session_id,
                "started_at": snap.started_at,
                "closed_at": snap.closed_at,
                "open_claim_ids": list(snap.open_claim_ids),
                "active_goal_ids": list(snap.active_goal_ids),
                "policy_decision_ids": list(snap.policy_decision_ids),
                "state_summary": snap.state_summary,
            }
        )
        return recomputed == snap.snapshot_hash

    def session_chain(self) -> tuple[str, ...]:
        return tuple(self._order)
