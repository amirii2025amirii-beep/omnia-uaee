from pathlib import Path
from jarvis.core.states import TaskState, transition
from jarvis.core.audit import AuditLog
from jarvis.models.gateway import ModelGateway
from jarvis.tools.broker import ToolBroker

class Orchestrator:
    def __init__(self, store, data_dir):
        self.store = store
        self.data_dir = Path(data_dir)
        self.audit = AuditLog(self.data_dir / "logs" / "audit.jsonl")
        self.gateway = ModelGateway()
        self.tools = ToolBroker(self.data_dir / "workspace", self.audit)
    def _move(self, tid, old, new):
        transition(old, new)
        self.store.set_state(tid, new.value)
        self.audit.record("task.transition", tid, details={"from": old.value, "to": new.value})
    def run_task(self, objective):
        tid = self.store.create_task(objective)
        state = TaskState.RECEIVED
        try:
            self._move(tid, state, TaskState.PLANNED); state = TaskState.PLANNED
            self._move(tid, state, TaskState.AUTHORIZED); state = TaskState.AUTHORIZED
            self._move(tid, state, TaskState.RUNNING); state = TaskState.RUNNING
            response = self.gateway.complete([{"role":"user","content":objective}])
            self._move(tid, state, TaskState.VALIDATING); state = TaskState.VALIDATING
            self._move(tid, state, TaskState.COMPLETED)
            self.audit.record("task.completed", tid, details={"provider": response.provider, "mocked": response.mocked})
            return {"task_id": tid, "status":"COMPLETED",
                    "summary": response.text, "mocked": response.mocked}
        except Exception as exc:
            try:
                self.store.set_state(tid, "FAILED")
            except Exception:
                pass
            self.audit.record("task.failed", tid, decision="ERROR",
                              details={"error_type": type(exc).__name__})
            return {"task_id":tid, "status":"FAILED", "summary":type(exc).__name__}
