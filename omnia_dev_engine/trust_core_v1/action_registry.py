from __future__ import annotations

from dataclasses import dataclass, field

from omnia_dev_engine.trust_core_v1.universal_data_model import (
    ALLOWED_EXECUTION_STATES,
    Action,
    _require_non_empty,
    _require_timestamp,
)


@dataclass(frozen=True)
class ActionTransitionRecord:
    action_id: str
    recorded_at: str
    execution_status: str
    authorization_id: str | None = None
    output_digest: str | None = None
    note: str = ""

    def __post_init__(self) -> None:
        _require_non_empty(self.action_id, "action_id")
        _require_timestamp(self.recorded_at, "recorded_at")
        if self.execution_status not in ALLOWED_EXECUTION_STATES:
            raise ValueError(f"Invalid execution_status: {self.execution_status}")


@dataclass
class ActionRegistry:
    """Additive registry for recorded agent actions, authorization links, and status history."""

    _actions: dict[str, Action] = field(default_factory=dict)
    _history: dict[str, list[ActionTransitionRecord]] = field(default_factory=dict)

    def register_action(self, action: Action, note: str = "ACTION_RECORDED") -> Action:
        if action.action_id in self._actions:
            raise ValueError(f"Action already registered: {action.action_id}")
        self._actions[action.action_id] = action
        self._history[action.action_id] = [
            ActionTransitionRecord(
                action_id=action.action_id,
                recorded_at=action.created_at,
                execution_status=action.execution_status,
                authorization_id=action.authorization_id,
                output_digest=action.output_digest,
                note=note,
            )
        ]
        return action

    def record_transition(
        self,
        action_id: str,
        recorded_at: str,
        execution_status: str,
        authorization_id: str | None = None,
        output_digest: str | None = None,
        note: str = "STATUS_TRANSITION",
    ) -> Action:
        _require_timestamp(recorded_at, "recorded_at")
        if execution_status not in ALLOWED_EXECUTION_STATES:
            raise ValueError(f"Invalid execution_status: {execution_status}")
        current = self.get_action(action_id)
        updated = Action(
            action_id=current.action_id,
            task_id=current.task_id,
            agent_id=current.agent_id,
            action_type=current.action_type,
            created_at=current.created_at,
            schema_version=current.schema_version,
            authorization_id=authorization_id if authorization_id is not None else current.authorization_id,
            execution_status=execution_status,
            input_digest=current.input_digest,
            output_digest=output_digest if output_digest is not None else current.output_digest,
            metadata={**current.metadata, "last_transition_at": recorded_at},
        )
        self._actions[action_id] = updated
        self._history.setdefault(action_id, []).append(
            ActionTransitionRecord(
                action_id=action_id,
                recorded_at=recorded_at,
                execution_status=execution_status,
                authorization_id=updated.authorization_id,
                output_digest=updated.output_digest,
                note=note,
            )
        )
        return updated

    def get_action(self, action_id: str) -> Action:
        if action_id not in self._actions:
            raise KeyError(f"Unknown action_id: {action_id}")
        return self._actions[action_id]

    def history(self, action_id: str) -> tuple[ActionTransitionRecord, ...]:
        if action_id not in self._history:
            raise KeyError(f"Unknown action_id: {action_id}")
        return tuple(self._history[action_id])

    def by_task(self, task_id: str) -> tuple[Action, ...]:
        return tuple(a for a in self._actions.values() if a.task_id == task_id)
