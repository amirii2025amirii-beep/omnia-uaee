"""Phase 62: governed task registry with role-based delegation (P3).

PLANNER agents create tasks, WORKER agents get assigned and complete
them. Every role check is a fail-closed pre-execution guard backed by
the governed agent registry; every accepted transition produces a
signed receipt and an append-only, hash-chained journal entry.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from pathlib import Path

from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule

EXECUTOR_KIND = "TASK"
ACTION_CREATE = "TASK:REGISTER"
ACTION_ASSIGN = "TASK:ASSIGN"
ACTION_COMPLETE = "TASK:COMPLETE"
SCOPE_CREATE = "task:register"
SCOPE_ASSIGN = "task:assign"
SCOPE_COMPLETE = "task:complete"
TASK_STATUSES = ("PENDING", "ASSIGNED", "COMPLETED", "FAILED")
ROLE_PLANNER = "PLANNER"
ROLE_WORKER = "WORKER"


def _canonical(body: dict) -> str:
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _digest(prev: str, body: dict) -> str:
    blob = _canonical({"prev": prev, "body": body})
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class TaskRecord:
    task_id: str
    title: str
    created_by: str
    status: str = "PENDING"
    assigned_to: str = ""
    created_at: str = ""
    refs: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.task_id or not self.task_id.strip():
            raise ValueError("TASK_ID_REQUIRED")
        if not self.created_by or not self.created_by.strip():
            raise ValueError("CREATED_BY_REQUIRED")
        if self.status not in TASK_STATUSES:
            raise ValueError(f"BAD_TASK_STATUS:{self.status}")

    def payload(self) -> dict:
        return {
            "task_id": self.task_id,
            "title": self.title,
            "created_by": self.created_by,
            "assigned_to": self.assigned_to,
            "status": self.status,
            "created_at": self.created_at,
            "refs": list(self.refs),
        }

    @staticmethod
    def from_payload(body: dict) -> "TaskRecord":
        return TaskRecord(
            task_id=str(body.get("task_id", "")),
            title=str(body.get("title", "")),
            created_by=str(body.get("created_by", "")),
            status=str(body.get("status", "PENDING")),
            assigned_to=str(body.get("assigned_to", "")),
            created_at=str(body.get("created_at", "")),
            refs=tuple(body.get("refs", ())),
        )


class TaskRegistryStore:
    """Append-only hash-chained JSONL journal of task transitions.

    Each lifecycle transition (create/assign/complete) appends a new
    entry; the latest entry per task_id is the live record.
    """

    def __init__(self, path: Path) -> None:
        self._path = Path(path)
        self._entries: list[dict] = []
        if self._path.exists():
            for line in self._path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line:
                    self._entries.append(json.loads(line))

    def append(self, record: TaskRecord) -> dict:
        prev = self._entries[-1]["entry_hash"] if self._entries else ""
        body = record.payload()
        entry = {
            "body": body,
            "prev_entry_hash": prev,
            "entry_hash": _digest(prev, body),
        }
        with self._path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, sort_keys=True, ensure_ascii=False) + "\n")
        self._entries.append(entry)
        return dict(entry)

    def _latest(self, task_id: str) -> dict | None:
        for entry in reversed(self._entries):
            if entry.get("body", {}).get("task_id") == task_id:
                return entry
        return None

    def has(self, task_id: str) -> bool:
        return self._latest(task_id) is not None

    def get(self, task_id: str) -> TaskRecord | None:
        entry = self._latest(task_id)
        if entry is None:
            return None
        return TaskRecord.from_payload(entry["body"])

    def all_tasks(self) -> list[TaskRecord]:
        seen: set[str] = set()
        records: list[TaskRecord] = []
        for entry in reversed(self._entries):
            task_id = entry.get("body", {}).get("task_id")
            if task_id and task_id not in seen:
                seen.add(task_id)
                records.append(TaskRecord.from_payload(entry["body"]))
        return list(reversed(records))

    def count(self) -> int:
        return len(self._entries)

    def verify_chain(self) -> bool:
        prev = ""
        for entry in self._entries:
            body = entry.get("body", {})
            if entry.get("prev_entry_hash") != prev:
                return False
            if entry.get("entry_hash") != _digest(prev, body):
                return False
            prev = entry["entry_hash"]
        return True


class GovernedTaskRegistry:
    """RBAC-guarded task lifecycle over the governed runtime."""

    def __init__(self, runtime, store: TaskRegistryStore, agents) -> None:
        self._runtime = runtime
        self._store = store
        self._agents = agents
        runtime.register_executor(EXECUTOR_KIND, self._handle)

    # -- policy ------------------------------------------------------------
    def _allow(self, rule_id: str, action_type: str, scope: str, description: str) -> None:
        self._runtime.add_rule(PolicyRule(
            rule_id=rule_id,
            action_type=action_type,
            risk_level="LOW",
            verdict="ALLOW",
            allowed_scopes=(scope,),
            description=description,
        ))

    def allow_creation(self) -> None:
        self._allow("allow-task-register", ACTION_CREATE, SCOPE_CREATE, "allow governed task creation")

    def allow_assignment(self) -> None:
        self._allow("allow-task-assign", ACTION_ASSIGN, SCOPE_ASSIGN, "allow governed task assignment")

    def allow_completion(self) -> None:
        self._allow("allow-task-complete", ACTION_COMPLETE, SCOPE_COMPLETE, "allow governed task completion")

    def allow_all(self) -> None:
        self.allow_creation()
        self.allow_assignment()
        self.allow_completion()

    # -- broker plumbing -----------------------------------------------------
    def _handle(self, arguments: dict) -> dict:
        return {"op": str(arguments.get("op", "")), "accepted": True}

    @staticmethod
    def _field(obj, name: str, default=None):
        if isinstance(obj, dict):
            return obj.get(name, default)
        return getattr(obj, name, default)

    def _blocked(self, receipt) -> dict:
        status = str(self._field(receipt, "status", "EXECUTION_FAILED"))
        note = ""
        for key in ("error_note", "error", "note", "message", "reason"):
            value = self._field(receipt, key, "")
            if value:
                note = str(value)
                break
        return {"status": status, "stored": None, "error_note": note, "receipt": receipt}

    def _run(self, execution_id: str, subject_id: str, action_type: str,
             scope: str, arguments: dict) -> dict:
        receipt = self._runtime.execute(
            execution_id=execution_id,
            subject_id=subject_id,
            action_type=action_type,
            scope=scope,
            risk_level="LOW",
            executor_kind=EXECUTOR_KIND,
            arguments=arguments,
        )
        status = str(self._field(receipt, "status", ""))
        if status != "EXECUTED":
            return self._blocked(receipt)
        return receipt

    def _require_role(self, agent_id: str, required_roles) -> None:
        if not self._agents.verify_chain():
            raise ValueError("AGENT_CHAIN_BROKEN")
        info = self._agents.get(agent_id)
        if not info or not info.get("agent"):
            raise ValueError(f"UNKNOWN_AGENT:{agent_id}")
        role = str(info["agent"].get("role", ""))
        allowed = (required_roles,) if isinstance(required_roles, str) else tuple(required_roles)
        if role not in allowed:
            required = "|".join(allowed)
            raise ValueError(f"ROLE_NOT_PERMITTED:{required}:{role}")

    # -- lifecycle -----------------------------------------------------------
    def create_task(self, execution_id: str, task: TaskRecord) -> dict:
        self._require_role(task.created_by, ROLE_PLANNER)
        if self._store.has(task.task_id):
            raise ValueError(f"DUPLICATE_TASK_ID:{task.task_id}")
        result = self._run(
            execution_id, task.created_by, ACTION_CREATE, SCOPE_CREATE,
            {"op": "REGISTER", "task": task.payload()},
        )
        if self._field(result, "status") != "EXECUTED":
            return result
        self._store.append(task)
        stored = dict(task.payload())
        stored["receipt_digest"] = str(self._field(result, "output_digest", ""))
        return {"status": "EXECUTED", "stored": stored, "error_note": "", "receipt": result}

    def assign_task(self, execution_id: str, task_id: str, worker_id: str,
                    allowed_roles: tuple[str, ...] = ("WORKER",)) -> dict:
        record = self._store.get(task_id)
        if record is None:
            raise ValueError(f"UNKNOWN_TASK:{task_id}")
        if record.status != "PENDING":
            raise ValueError(f"BAD_TASK_STATE:{task_id}:{record.status}")
        self._require_role(worker_id, allowed_roles)
        result = self._run(
            execution_id, worker_id, ACTION_ASSIGN, SCOPE_ASSIGN,
            {"op": "ASSIGN", "task_id": task_id, "worker_id": worker_id},
        )
        if self._field(result, "status") != "EXECUTED":
            return result
        updated = replace(record, status="ASSIGNED", assigned_to=worker_id)
        self._store.append(updated)
        stored = dict(updated.payload())
        stored["receipt_digest"] = str(self._field(result, "output_digest", ""))
        return {"status": "EXECUTED", "stored": stored, "error_note": "", "receipt": result}

    def complete_task(self, execution_id: str, task_id: str, worker_id: str,
                      allowed_roles: tuple[str, ...] = ("WORKER",)) -> dict:
        record = self._store.get(task_id)
        if record is None:
            raise ValueError(f"UNKNOWN_TASK:{task_id}")
        if record.status != "ASSIGNED":
            raise ValueError(f"TASK_NOT_ASSIGNED:{task_id}")
        if record.assigned_to != worker_id:
            raise ValueError(f"NOT_ASSIGNEE:{task_id}:{worker_id}")
        self._require_role(worker_id, allowed_roles)
        result = self._run(
            execution_id, worker_id, ACTION_COMPLETE, SCOPE_COMPLETE,
            {"op": "COMPLETE", "task_id": task_id},
        )
        if self._field(result, "status") != "EXECUTED":
            return result
        updated = replace(record, status="COMPLETED")
        self._store.append(updated)
        stored = dict(updated.payload())
        stored["receipt_digest"] = str(self._field(result, "output_digest", ""))
        return {"status": "EXECUTED", "stored": stored, "error_note": "", "receipt": result}

    # -- read model ------------------------------------------------------------
    def has(self, task_id: str) -> bool:
        return self._store.has(task_id)

    def get(self, task_id: str) -> dict | None:
        record = self._store.get(task_id)
        return record.payload() if record else None

    def count(self) -> int:
        return self._store.count()

    def verify_chain(self) -> bool:
        return self._store.verify_chain()
