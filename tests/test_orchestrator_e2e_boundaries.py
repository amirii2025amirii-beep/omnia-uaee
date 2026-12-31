import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from jarvis.core.orchestrator import Orchestrator


class DummyStore:
    def __init__(self):
        self.states = {}
        self.seq = 0

    def create_task(self, objective):
        self.seq += 1
        tid = f"task-{self.seq}"
        self.states[tid] = "RECEIVED"
        return tid

    def set_state(self, tid, state):
        self.states[tid] = state


class TestOrchestratorE2EBoundaries(unittest.TestCase):

    def make_orchestrator(self, tmp):
        store = DummyStore()
        orch = Orchestrator(store=store, data_dir=Path(tmp))
        return orch, store

    def run_multi(self, orch, runs):
        targets = json.dumps([
            {"provider": "mock", "model": "m1", "allow_live": False}
        ])
        fake = SimpleNamespace(runs=runs)

        with patch.dict(os.environ, {
            "OMNIA_MULTI_MODEL_TARGETS": targets,
            "OMNIA_ALLOW_LIVE_MODELS": "0",
        }), patch.object(
            orch.multi_model_engine, "execute", return_value=fake
        ):
            return orch.run_task("boundary test")

    def read_events(self, tmp):
        path = Path(tmp) / "logs" / "audit.jsonl"
        return [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
        ]

    def test_empty_successful_response_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            orch, store = self.make_orchestrator(tmp)
            result = self.run_multi(orch, [
                SimpleNamespace(
                    status="SUCCESS", provider="mock",
                    model="m1", text="  ", mocked=True
                )
            ])
            self.assertEqual(result["status"], "FAILED")
            self.assertEqual(result["summary"], "ValueError")
            self.assertEqual(store.states[result["task_id"]], "FAILED")

    def test_invalid_model_identity_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            orch, store = self.make_orchestrator(tmp)
            result = self.run_multi(orch, [
                SimpleNamespace(
                    status="SUCCESS", provider="",
                    model="m1", text="response", mocked=True
                )
            ])
            self.assertEqual(result["status"], "FAILED")
            self.assertEqual(result["summary"], "ValueError")
            self.assertEqual(store.states[result["task_id"]], "FAILED")

    def test_duplicate_successful_model_identity_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            orch, store = self.make_orchestrator(tmp)
            result = self.run_multi(orch, [
                SimpleNamespace(
                    status="SUCCESS", provider="mock",
                    model="same", text="first", mocked=True
                ),
                SimpleNamespace(
                    status="SUCCESS", provider="mock",
                    model="same", text="second", mocked=True
                ),
            ])
            self.assertEqual(result["status"], "FAILED")
            self.assertEqual(result["summary"], "ValueError")
            self.assertEqual(store.states[result["task_id"]], "FAILED")

    def test_pipeline_failure_is_audited(self):
        with tempfile.TemporaryDirectory() as tmp:
            orch, store = self.make_orchestrator(tmp)
            recorded = []
            orig_record = orch.audit.record

            def spy_record(action, task_id=None, actor="system", decision="INFO", details=None):
                recorded.append((action, decision, details))
                return orig_record(action, task_id=task_id, actor=actor, decision=decision, details=details)

            with patch.object(
                orch.gateway, "complete",
                return_value=SimpleNamespace(
                    text="response", provider="mock",
                    model="m1", mocked=True
                )
            ), patch.object(
                orch.intelligence_pipeline,
                "process_preexecuted",
                side_effect=RuntimeError("PIPELINE_FAILURE")
            ), patch.object(
                orch.audit, "record", side_effect=spy_record
            ):
                result = orch.run_task("pipeline failure test")

            self.assertEqual(result["status"], "FAILED")
            self.assertEqual(result["summary"], "RuntimeError")
            self.assertEqual(store.states[result["task_id"]], "FAILED")

            failed_calls = [item for item in recorded if item[0] == "task.failed"]
            self.assertEqual(len(failed_calls), 1)
            _, decision, details = failed_calls[0]
            self.assertEqual(decision, "ERROR")
            self.assertEqual(details["error_code"], "EXECUTION_EMPTY_OR_FAILED")

            events = self.read_events(tmp)
            failures = [e for e in events if e.get("action") == "task.failed"]
            self.assertEqual(len(failures), 1)
            self.assertEqual(failures[0]["decision"], "ERROR")
            self.assertTrue(failures[0]["details_digest"])

    def test_no_evidence_preserves_unknown_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            orch, store = self.make_orchestrator(tmp)
            with patch.dict(os.environ, {
                "OMNIA_MULTI_MODEL_TARGETS": "",
                "OMNIA_ALLOW_LIVE_MODELS": "0",
            }):
                result = orch.run_task("unknown evidence test")

            self.assertEqual(result["status"], "COMPLETED")
            self.assertEqual(
                result["intelligence"]["evidence_status"], "UNKNOWN"
            )
            self.assertEqual(
                result["intelligence"]["verification_status"],
                "NOT_INDEPENDENTLY_VERIFIED"
            )
            self.assertEqual(store.states[result["task_id"]], "COMPLETED")


if __name__ == "__main__":
    unittest.main()
