import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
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
    def _run_with_spy(self, orch, objective):
        recorded = []
        orig_record = orch.audit.record

        def spy_record(action, task_id=None, actor="system", decision="INFO", details=None):
            recorded.append((action, decision, details))
            return orig_record(action, task_id=task_id, actor=actor, decision=decision, details=details)

        with patch.object(orch.audit, "record", side_effect=spy_record):
            result = orch.run_task(objective)

        failed_calls = [item for item in recorded if item[0] == "task.failed"]
        self.assertEqual(len(failed_calls), 1)
        return result, failed_calls[0]

    def test_empty_objective_records_validation_error_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _DummyStore()
            orch = Orchestrator(store=store, data_dir=Path(tmp))

            result, (_, decision, details) = self._run_with_spy(orch, "   ")
            self.assertEqual(result["status"], "FAILED")
            self.assertEqual(result["summary"], "ValueError")
            self.assertEqual(store.states[result["task_id"]], "FAILED")
            self.assertEqual(decision, "ERROR")
            self.assertEqual(details, {"error_type": "ValueError", "error_code": "VALIDATION_ERROR"})

            audit_path = Path(tmp) / "logs" / "audit.jsonl"
            events = [json.loads(line) for line in audit_path.read_text(encoding="utf-8").splitlines()]
            failed_events = [e for e in events if e["action"] == "task.failed"]
            self.assertEqual(len(failed_events), 1)
            self.assertTrue(failed_events[0]["details_digest"])

    def test_invalid_target_json_records_error_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _DummyStore()
            orch = Orchestrator(store=store, data_dir=Path(tmp))
            env = {"OMNIA_MULTI_MODEL_TARGETS": "{not-json", "OMNIA_ALLOW_LIVE_MODELS": ""}

            with patch.dict(os.environ, env, clear=False):
                result, (_, decision, details) = self._run_with_spy(orch, "check json")

            self.assertEqual(result["status"], "FAILED")
            self.assertEqual(result["summary"], "JSONDecodeError")
            self.assertEqual(decision, "ERROR")
            self.assertEqual(details, {"error_type": "JSONDecodeError", "error_code": "INVALID_TARGET_JSON"})

    def test_live_target_without_permission_records_permission_denied(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _DummyStore()
            orch = Orchestrator(store=store, data_dir=Path(tmp))
            targets = json.dumps([{"provider": "openai", "model": "gpt-4o", "allow_live": False}])
            env = {"OMNIA_MULTI_MODEL_TARGETS": targets, "OMNIA_ALLOW_LIVE_MODELS": "0"}

            with patch.dict(os.environ, env, clear=False):
                result, (_, decision, details) = self._run_with_spy(orch, "check live guard")

            self.assertEqual(result["status"], "FAILED")
            self.assertEqual(result["summary"], "PermissionError")
            self.assertEqual(decision, "ERROR")
            self.assertEqual(details, {"error_type": "PermissionError", "error_code": "PERMISSION_DENIED"})

    def test_empty_successful_runs_records_execution_error_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _DummyStore()
            orch = Orchestrator(store=store, data_dir=Path(tmp))
            targets = json.dumps([{"provider": "mock", "model": "mock-1", "allow_live": False}])
            fake_result = SimpleNamespace(runs=[SimpleNamespace(status="FAILED", provider="mock", model="mock-1", text="", mocked=True)])

            with patch.dict(os.environ, {"OMNIA_MULTI_MODEL_TARGETS": targets}, clear=False), patch.object(
                orch.multi_model_engine, "execute", return_value=fake_result
            ):
                result, (_, decision, details) = self._run_with_spy(orch, "check empty runs")

            self.assertEqual(result["status"], "FAILED")
            self.assertEqual(result["summary"], "RuntimeError")
            self.assertEqual(decision, "ERROR")
            self.assertEqual(details, {"error_type": "RuntimeError", "error_code": "EXECUTION_EMPTY_OR_FAILED"})

    def test_unclassified_exception_records_unclassified_error_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _DummyStore()
            orch = Orchestrator(store=store, data_dir=Path(tmp))

            with patch.object(orch.gateway, "complete", side_effect=KeyError("MISSING_KEY")):
                result, (_, decision, details) = self._run_with_spy(orch, "check unclassified")

            self.assertEqual(result["status"], "FAILED")
            self.assertEqual(result["summary"], "KeyError")
            self.assertEqual(decision, "ERROR")
            self.assertEqual(details, {"error_type": "KeyError", "error_code": "UNCLASSIFIED_ERROR"})


if __name__ == "__main__":
    unittest.main()
