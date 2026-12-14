from __future__ import annotations

from dataclasses import dataclass, field

from omnia_dev_engine.trust_core_v1.universal_data_model import _require_non_empty, _require_timestamp


@dataclass(frozen=True)
class GoalCheckpoint:
    checkpoint_id: str
    goal_id: str
    recorded_at: str
    completed_steps: tuple[str, ...]
    pending_steps: tuple[str, ...]
    goal_aligned: bool = True
    halted_reason: str | None = None
    note: str = ""

    def __post_init__(self) -> None:
        _require_non_empty(self.checkpoint_id, "checkpoint_id")
        _require_non_empty(self.goal_id, "goal_id")
        _require_timestamp(self.recorded_at, "recorded_at")


@dataclass
class LongHorizonGoalTracker:
    """Tracks multi-step goals, checkpoints, drift detection, and recovery without false completion."""

    _goals: dict[str, str] = field(default_factory=dict)
    _checkpoints: dict[str, list[GoalCheckpoint]] = field(default_factory=dict)

    def register_goal(self, goal_id: str, objective: str, created_at: str, initial_steps: tuple[str, ...]) -> GoalCheckpoint:
        _require_non_empty(goal_id, "goal_id")
        _require_non_empty(objective, "objective")
        _require_timestamp(created_at, "created_at")
        if goal_id in self._goals:
            raise ValueError(f"Goal already registered: {goal_id}")
        self._goals[goal_id.strip()] = objective.strip()
        cp = GoalCheckpoint(
            checkpoint_id=f"{goal_id}-cp-init",
            goal_id=goal_id.strip(),
            recorded_at=created_at,
            completed_steps=(),
            pending_steps=tuple(s.strip() for s in initial_steps if s.strip()),
            goal_aligned=True,
            halted_reason=None,
            note="GOAL_INITIALIZED",
        )
        self._checkpoints[goal_id.strip()] = [cp]
        return cp

    def advance(
        self,
        goal_id: str,
        checkpoint_id: str,
        recorded_at: str,
        finished_step: str,
        goal_aligned: bool = True,
        halted_reason: str | None = None,
        note: str = "STEP_PROGRESSED",
    ) -> GoalCheckpoint:
        _require_non_empty(finished_step, "finished_step")
        hist = self._require_goal(goal_id)
        prev = hist[-1]
        step = finished_step.strip()
        next_completed = tuple(dict.fromkeys((*prev.completed_steps, step)))
        next_pending = tuple(s for s in prev.pending_steps if s != step)
        cp = GoalCheckpoint(
            checkpoint_id=checkpoint_id,
            goal_id=goal_id.strip(),
            recorded_at=recorded_at,
            completed_steps=next_completed,
            pending_steps=next_pending,
            goal_aligned=goal_aligned,
            halted_reason=halted_reason,
            note=note,
        )
        hist.append(cp)
        return cp

    def halt_or_drift(
        self,
        goal_id: str,
        checkpoint_id: str,
        recorded_at: str,
        reason: str,
        goal_aligned: bool = False,
    ) -> GoalCheckpoint:
        _require_non_empty(reason, "reason")
        hist = self._require_goal(goal_id)
        prev = hist[-1]
        cp = GoalCheckpoint(
            checkpoint_id=checkpoint_id,
            goal_id=goal_id.strip(),
            recorded_at=recorded_at,
            completed_steps=prev.completed_steps,
            pending_steps=prev.pending_steps,
            goal_aligned=goal_aligned,
            halted_reason=reason.strip(),
            note="GOAL_HALTED_OR_DRIFT_DETECTED",
        )
        hist.append(cp)
        return cp

    def recover_from_last_aligned_checkpoint(self, goal_id: str, recovery_checkpoint_id: str, recovered_at: str) -> GoalCheckpoint:
        _require_timestamp(recovered_at, "recovered_at")
        hist = self._require_goal(goal_id)
        aligned = [c for c in hist if c.goal_aligned and c.halted_reason is None]
        if not aligned:
            raise RuntimeError(f"No aligned checkpoint available for recovery in goal {goal_id}")
        base = aligned[-1]
        cp = GoalCheckpoint(
            checkpoint_id=recovery_checkpoint_id,
            goal_id=goal_id.strip(),
            recorded_at=recovered_at,
            completed_steps=base.completed_steps,
            pending_steps=base.pending_steps,
            goal_aligned=True,
            halted_reason=None,
            note=f"RECOVERED_FROM_{base.checkpoint_id}",
        )
        hist.append(cp)
        return cp

    def is_goal_complete(self, goal_id: str) -> bool:
        hist = self._require_goal(goal_id)
        latest = hist[-1]
        # Producing an output never counts as complete if steps remain pending, drift occurred, or run halted.
        return len(latest.pending_steps) == 0 and latest.goal_aligned and latest.halted_reason is None

    def checkpoints(self, goal_id: str) -> tuple[GoalCheckpoint, ...]:
        return tuple(self._require_goal(goal_id))

    def _require_goal(self, goal_id: str) -> list[GoalCheckpoint]:
        key = goal_id.strip()
        if key not in self._checkpoints:
            raise KeyError(f"Unknown goal_id: {goal_id}")
        return self._checkpoints[key]
