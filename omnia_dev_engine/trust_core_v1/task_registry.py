from __future__ import annotations

from dataclasses import dataclass, field

from omnia_dev_engine.trust_core_v1.universal_data_model import Task, _require_non_empty, _require_timestamp

ALLOWED_TASK_STATES: tuple[str, ...] = (
    "CREATED",
    "ASSIGNED",
    "IN_PROGRESS",
    "CHECKPOINTED",
    "COMPLETED",
    "HALTED",
    "FAILED",
)


@dataclass(frozen=True)
class TaskCheckpointRecord:
    checkpoint_id: str
    task_id: str
    recorded_at: str
    status: str
    progress_note: str = ""
    artifact_ref: str | None = None

    def __post_init__(self) -> None:
        _require_non_empty(self.checkpoint_id, "checkpoint_id")
        _require_non_empty(self.task_id, "task_id")
        _require_timestamp(self.recorded_at, "recorded_at")
        if self.status not in ALLOWED_TASK_STATES:
            raise ValueError(f"Invalid task status: {self.status}")


@dataclass
class TaskRegistry:
    """Additive registry for parent/child tasks, agent assignments, states, and checkpoints."""

    _tasks: dict[str, Task] = field(default_factory=dict)
    _checkpoints: dict[str, list[TaskCheckpointRecord]] = field(default_factory=dict)

    def create_task(self, task: Task) -> Task:
        if task.task_id in self._tasks:
            raise ValueError(f"Task already exists: {task.task_id}")
        if task.status not in ALLOWED_TASK_STATES:
            raise ValueError(f"Invalid initial task status: {task.status}")
        if task.parent_task_id is not None and task.parent_task_id not in self._tasks:
            raise KeyError(f"Parent task not found: {task.parent_task_id}")
        self._tasks[task.task_id] = task
        self._checkpoints[task.task_id] = [
            TaskCheckpointRecord(
                checkpoint_id=f"{task.task_id}-cp-0",
                task_id=task.task_id,
                recorded_at=task.created_at,
                status=task.status,
                progress_note="TASK_CREATED",
                artifact_ref=task.checkpoint_ref,
            )
        ]
        return task

    def assign_agent(self, task_id: str, agent_id: str, updated_at: str) -> Task:
        _require_non_empty(agent_id, "agent_id")
        _require_timestamp(updated_at, "updated_at")
        current = self.get_task(task_id)
        next_status = "ASSIGNED" if current.status == "CREATED" else current.status
        updated = Task(
            task_id=current.task_id,
            objective=current.objective,
            created_at=current.created_at,
            schema_version=current.schema_version,
            parent_task_id=current.parent_task_id,
            assigned_agent_id=agent_id.strip(),
            status=next_status,
            checkpoint_ref=current.checkpoint_ref,
            metadata={**current.metadata, "assigned_at": updated_at},
        )
        self._tasks[task_id] = updated
        return updated

    def record_checkpoint(
        self,
        task_id: str,
        checkpoint_id: str,
        recorded_at: str,
        status: str,
        progress_note: str = "",
        artifact_ref: str | None = None,
    ) -> Task:
        if status not in ALLOWED_TASK_STATES:
            raise ValueError(f"Invalid task status: {status}")
        current = self.get_task(task_id)
        cp = TaskCheckpointRecord(
            checkpoint_id=checkpoint_id,
            task_id=task_id,
            recorded_at=recorded_at,
            status=status,
            progress_note=progress_note,
            artifact_ref=artifact_ref,
        )
        self._checkpoints.setdefault(task_id, []).append(cp)
        updated = Task(
            task_id=current.task_id,
            objective=current.objective,
            created_at=current.created_at,
            schema_version=current.schema_version,
            parent_task_id=current.parent_task_id,
            assigned_agent_id=current.assigned_agent_id,
            status=status,
            checkpoint_ref=artifact_ref if artifact_ref is not None else current.checkpoint_ref,
            metadata={**current.metadata, "last_checkpoint_at": recorded_at},
        )
        self._tasks[task_id] = updated
        return updated

    def get_task(self, task_id: str) -> Task:
        if task_id not in self._tasks:
            raise KeyError(f"Unknown task_id: {task_id}")
        return self._tasks[task_id]

    def subtasks(self, parent_task_id: str) -> tuple[Task, ...]:
        self.get_task(parent_task_id)
        return tuple(t for t in self._tasks.values() if t.parent_task_id == parent_task_id)

    def checkpoints(self, task_id: str) -> tuple[TaskCheckpointRecord, ...]:
        self.get_task(task_id)
        return tuple(self._checkpoints.get(task_id, ()))
