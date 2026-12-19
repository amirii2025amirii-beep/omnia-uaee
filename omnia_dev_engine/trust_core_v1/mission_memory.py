from __future__ import annotations

import json
from typing import Any

from omnia_dev_engine.trust_core_v1.collective_memory import (
    GovernedCollectiveMemory,
    MemoryEntry,
)
from omnia_dev_engine.trust_core_v1.memory_links import GovernedLinkedMemory


def _safe_json(value: Any) -> str:
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    except (TypeError, ValueError):
        return repr(value)


class MissionMemoryBridge:
    """Records mission results into governed collective memory as signed entries."""

    def __init__(
        self,
        memory: GovernedCollectiveMemory,
        linked: GovernedLinkedMemory | None = None,
    ) -> None:
        self._memory = memory
        self._linked = linked

    def _write(self, *, execution_id: str, entry: MemoryEntry) -> dict[str, Any]:
        if self._linked is not None:
            return self._linked.write_linked(execution_id=execution_id, entry=entry)
        return self._memory.write(execution_id=execution_id, entry=entry)

    def record_mission_result(
        self,
        *,
        execution_id: str,
        result: Any,
        created_at: str,
        agent_id: str = "autopilot",
    ) -> dict[str, Any]:
        mission_id = result.mission_id
        summary = {
            "mission_id": mission_id,
            "steps_planned": result.steps_planned,
            "steps_executed": result.steps_executed,
            "stopped_reason": result.stopped_reason,
            "step_statuses": _safe_json(result.step_statuses),
        }
        entry_id = f"mission:{mission_id}"
        entry = MemoryEntry(
            entry_id=entry_id,
            agent_id=agent_id,
            key=f"mission:{mission_id}",
            content=_safe_json(summary),
            created_at=created_at,
        )
        written = self._write(execution_id=execution_id, entry=entry)
        results = [{
            "entry_id": entry_id,
            "status": written["status"],
            "error_note": written["error_note"],
        }]
        recorded = getattr(result, "evaluations_recorded", [])
        if isinstance(recorded, (list, tuple)):
            for ev_id in recorded:
                ev_entry_id = f"eval:{ev_id}"
                if self._memory.has(ev_entry_id):
                    continue
                ev_entry = MemoryEntry(
                    entry_id=ev_entry_id,
                    agent_id=agent_id,
                    key=f"evaluation:{ev_id}",
                    content=_safe_json({"evaluation_id": ev_id, "mission_id": mission_id}),
                    created_at=created_at,
                )
                ev_written = self._write(
                    execution_id=f"{execution_id}:eval:{ev_id}", entry=ev_entry)
                results.append({
                    "entry_id": ev_entry_id,
                    "status": ev_written["status"],
                    "error_note": ev_written["error_note"],
                })
        return {"results": results}
