import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis.core.orchestrator import Orchestrator


class _DummyStore:
    def __init__(self):
        self.states = {}
        self._seq = 0

    def create_task(self, objective):
        self._seq += 1
        tid = f"task-{self._seq}"
        self.states[tid] = "RECEIVED"
        return tid

    def set_state(self, tid, state):
        self.states[tid] = state


class TestOrchestratorErrorAudit(unittest.TestCase):
    def test_empty_objective_records_validation_error_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _DummyStore()
            orch = Orchestrator(store=store, data_dir=Path(tmp))
            recorded = []
            orig_record = orch.audit.record

            def spy_record(action, task_id=None, actor="system", decision="INFO", details=None):
                recorded.append((action, decision, details))
                return orig_record(action, task_id=task_id, actor=actor, decision=decision, details=details)

            with patch.object(orch.audit, "record", side_effect=spy_record):
                result = orch.run_task("   ")

            self.assertEqual(result["status"], "FAILED")
            self.assertEqual(result["summary"], "ValueError")
            self.assertEqual(store.states[result["task_id"]], "FAILED")

            failed_calls = [item for item in recorded if item[0] == "task.failed"]
            self.assertEqual(len(failed_calls), 1)
            _, decision, details = failed_calls[0]
            self.assertEqual(decision, "ERROR")
            self.assertEqual(details, {"error_type": "ValueError", "error_code": "VALIDATION_ERROR"})

            audit_path = Path(tmp) / "logs" / "audit.jsonl"
            events = [json.loads(line) for line in audit_path.read_text(encoding="utf-8").splitlines()]
            failed_events = [e for e in events if e["action"] == "task.failed"]
            self.assertEqual(len(failed_events), 1)
            self.assertTrue(failed_events[0]["details_digest"])


if __name__ == "__main__":
    unittest.main()
