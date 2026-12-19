"""Phase 63: governed multi-agent orchestrator (P3).

Composes the governed agent registry, task registry, and collective
memory bridge into a role-delegated mission loop: the PLANNER creates
the task, the orchestrator assigns a WORKER, the WORKER completes it,
and the outcome is recorded as a signed memory entry. The orchestrator
registers no new executor kind: every state change flows through
already-governed executors (AGENT / TASK / MEMORY), so every step
carries its own signed receipt.
"""

from __future__ import annotations

from types import SimpleNamespace

from omnia_dev_engine.trust_core_v1.governed_task_registry import TaskRecord

STEP_CREATE = "create"
STEP_ASSIGN = "assign"
STEP_COMPLETE = "complete"
STEP_MEMORY = "memory"
PLANNED_STEPS = (STEP_CREATE, STEP_ASSIGN, STEP_COMPLETE)


def _agent_id_of(item) -> str:
    if isinstance(item, dict):
        inner = item.get("agent")
        if isinstance(inner, dict):
            return str(inner.get("agent_id", ""))
        return str(item.get("agent_id", ""))
    return str(getattr(item, "agent_id", ""))


def _capabilities_of(item) -> tuple[str, ...]:
    if isinstance(item, dict):
        inner = item.get("agent")
        if isinstance(inner, dict):
            caps = inner.get("capabilities", ())
        else:
            caps = item.get("capabilities", ())
    else:
        caps = getattr(item, "capabilities", ())
    if isinstance(caps, str):
        caps = (caps,)
    return tuple(str(c) for c in caps or ())


def _pick_worker(agents, required: tuple[str, ...] = ()) -> str:
    needed = set(required)
    for item in agents.list("WORKER"):
        agent_id = _agent_id_of(item)
        if not agent_id:
            continue
        if needed and not needed.issubset(set(_capabilities_of(item))):
            continue
        return agent_id
    return ""


class AgentOrchestrator:
    def __init__(self, agents, tasks, bridge=None) -> None:
        self._agents = agents
        self._tasks = tasks
        self._bridge = bridge

    @staticmethod
    def _stopped(reason: str, steps: dict, last) -> dict:
        note = ""
        if isinstance(last, dict):
            note = str(last.get("error_note") or "")
        return {
            "status": "STOPPED",
            "stopped_reason": reason,
            "steps": dict(steps),
            "error_note": note,
        }

    def run_mission(self, mission_id: str, title: str, planner_id: str,
                    created_at: str = "",
                    required_capabilities: tuple[str, ...] = (),
                    validate: bool = False) -> dict:
        steps: dict[str, str] = {}
        task_id = f"task:{mission_id}"
        step_ids = {
            STEP_CREATE: f"{mission_id}:{STEP_CREATE}",
            STEP_ASSIGN: f"{mission_id}:{STEP_ASSIGN}",
            STEP_COMPLETE: f"{mission_id}:{STEP_COMPLETE}",
        }

        try:
            result = self._tasks.create_task(
                execution_id=step_ids[STEP_CREATE],
                task=TaskRecord(task_id=task_id, title=title, created_by=planner_id, created_at=created_at),
            )
        except ValueError as exc:
            if "DUPLICATE_TASK_ID" in str(exc):
                return self._stopped("ALREADY_DONE", steps, {"error_note": str(exc)})
            raise
        if result.get("status") != "EXECUTED":
            return self._stopped("CREATE_BLOCKED", steps, result)
        steps[STEP_CREATE] = "EXECUTED"

        worker_id = _pick_worker(self._agents, required_capabilities)
        if not worker_id:
            any_worker = _pick_worker(self._agents)
            reason = "NO_CAPABLE_WORKER" if any_worker else "NO_WORKER_AVAILABLE"
            return self._stopped(reason, steps, None)

        result = self._tasks.assign_task(
            execution_id=step_ids[STEP_ASSIGN], task_id=task_id, worker_id=worker_id,
        )
        if result.get("status") != "EXECUTED":
            return self._stopped("ASSIGN_BLOCKED", steps, result)
        steps[STEP_ASSIGN] = "EXECUTED"

        result = self._tasks.complete_task(
            execution_id=step_ids[STEP_COMPLETE], task_id=task_id, worker_id=worker_id,
        )
        if result.get("status") != "EXECUTED":
            return self._stopped("COMPLETE_BLOCKED", steps, result)
        steps[STEP_COMPLETE] = "EXECUTED"

        validation_worker_id = ""
        if validate:
            validator_id = ""
            for item in self._agents.list("VALIDATOR"):
                candidate = _agent_id_of(item)
                if candidate:
                    validator_id = candidate
                    break
            if not validator_id:
                return self._stopped("NO_VALIDATOR_AVAILABLE", steps, None)
            validation_task_id = f"task:validate:{mission_id}"
            vresult = self._tasks.create_task(
                execution_id=f"{mission_id}:validate:create",
                task=TaskRecord(task_id=validation_task_id,
                                title=f"validate {mission_id}",
                                created_by=planner_id, created_at=created_at),
            )
            if vresult.get("status") != "EXECUTED":
                return self._stopped("VALIDATE_CREATE_BLOCKED", steps, vresult)
            steps["validate_create"] = "EXECUTED"
            vresult = self._tasks.assign_task(
                execution_id=f"{mission_id}:validate:assign",
                task_id=validation_task_id, worker_id=validator_id,
                allowed_roles=("VALIDATOR",),
            )
            if vresult.get("status") != "EXECUTED":
                return self._stopped("VALIDATE_ASSIGN_BLOCKED", steps, vresult)
            steps["validate_assign"] = "EXECUTED"
            vresult = self._tasks.complete_task(
                execution_id=f"{mission_id}:validate:complete",
                task_id=validation_task_id, worker_id=validator_id,
                allowed_roles=("VALIDATOR",),
            )
            if vresult.get("status") != "EXECUTED":
                return self._stopped("VALIDATE_COMPLETE_BLOCKED", steps, vresult)
            steps["validate_complete"] = "EXECUTED"
            validation_worker_id = validator_id

        memory_entry_id = ""
        if self._bridge is not None:
            mres = self._bridge.record_mission_result(
                execution_id=f"{mission_id}:{STEP_MEMORY}",
                result=SimpleNamespace(**{
                    "mission_id": mission_id,
                    "task_id": task_id,
                    "worker_id": worker_id,
                    "validated_by": validation_worker_id,
                    "steps_planned": list(PLANNED_STEPS),
                    "steps_executed": list(steps),
                    "stopped_reason": None,
                    "step_statuses": dict(steps),
                }),
                created_at=created_at,
            )
            if isinstance(mres, dict) and mres.get("status") not in (None, "EXECUTED"):
                return self._stopped("MEMORY_BLOCKED", steps, mres)
            if isinstance(mres, dict):
                entry = mres.get("entry") or {}
                if isinstance(entry, dict):
                    memory_entry_id = str(entry.get("entry_id", ""))

        return {
            "status": "COMPLETED",
            "mission_id": mission_id,
            "task_id": task_id,
            "worker_id": worker_id,
            "steps": dict(steps),
            "memory_entry_id": memory_entry_id,
        }

    def mission_report(self, mission_id: str) -> dict:
        task_id = f"task:{mission_id}"
        task = self._tasks.get(task_id)
        entry = None
        if self._bridge is not None:
            memory = getattr(self._bridge, "_memory", None)
            if memory is not None and memory.has(f"mission:{mission_id}"):
                entry = memory.get(f"mission:{mission_id}")
        return {
            "mission_id": mission_id,
            "task_id": task_id,
            "exists": task is not None,
            "task_status": task.get("status") if isinstance(task, dict) else None,
            "assigned_to": task.get("assigned_to") if isinstance(task, dict) else None,
            "memory_recorded": entry is not None,
            "memory_entry": entry,
        }
