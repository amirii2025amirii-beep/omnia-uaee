from enum import Enum

class TaskState(str, Enum):
    RECEIVED = "RECEIVED"
    PLANNED = "PLANNED"
    AUTHORIZED = "AUTHORIZED"
    RUNNING = "RUNNING"
    VALIDATING = "VALIDATING"
    COMPLETED = "COMPLETED"
    NEEDS_APPROVAL = "NEEDS_APPROVAL"
    BLOCKED = "BLOCKED"
    FAILED = "FAILED"
    ROLLED_BACK = "ROLLED_BACK"
    CANCELLED = "CANCELLED"

_ALLOWED = {
    TaskState.RECEIVED: {TaskState.PLANNED, TaskState.BLOCKED, TaskState.CANCELLED},
    TaskState.PLANNED: {TaskState.AUTHORIZED, TaskState.NEEDS_APPROVAL, TaskState.BLOCKED, TaskState.CANCELLED},
    TaskState.AUTHORIZED: {TaskState.RUNNING, TaskState.CANCELLED},
    TaskState.RUNNING: {TaskState.VALIDATING, TaskState.FAILED, TaskState.ROLLED_BACK},
    TaskState.VALIDATING: {TaskState.COMPLETED, TaskState.FAILED, TaskState.ROLLED_BACK},
    TaskState.NEEDS_APPROVAL: {TaskState.AUTHORIZED, TaskState.CANCELLED, TaskState.BLOCKED},
    TaskState.BLOCKED: set(), TaskState.COMPLETED: set(), TaskState.FAILED: set(),
    TaskState.ROLLED_BACK: set(), TaskState.CANCELLED: set(),
}

def can_transition(old, new):
    return TaskState(new) in _ALLOWED[TaskState(old)]

def transition(old, new):
    old, new = TaskState(old), TaskState(new)
    if new not in _ALLOWED[old]:
        raise ValueError(f"Illegal task transition: {old.value} -> {new.value}")
    return new
