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


class TestOrchestratorE2EFusion(unittest.TestCase):
    def test_happy_path_filters_failed_runs_and_returns_fusion_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _DummyStore()
            orch = Orchestrator(store=store, data_dir=Path(tmp))
            targets = json.dumps(
                [
                    {"provider": "mock", "model": "m-ok", "allow_live": False},
                    {"provider": "mock", "model": "m-fail", "allow_live": False},
                ]
            )
            fake_runs = SimpleNamespace(
                runs=[
                    SimpleNamespace(status="SUCCESS", provider="mock", model="m-ok", text="candidate-ok", mocked=True),
                    SimpleNamespace(status="FAILED", provider="mock", model="m-fail", text="ignore-me", mocked=True),
                ]
            )

            with patch.dict(os.environ, {"OMNIA_MULTI_MODEL_TARGETS": targets}, clear=False), patch.object(
                orch.multi_model_engine, "execute", return_value=fake_runs
            ):
                result = orch.run_task("synthesize verified summary")

            self.assertEqual(result["status"], "COMPLETED")
            self.assertEqual(store.states[result["task_id"]], "COMPLETED")
            self.assertIn("intelligence", result)
            self.assertIsInstance(result["intelligence"], dict)
            self.assertTrue(result["summary"])

            audit_path = Path(tmp) / "logs" / "audit.jsonl"
            events = [json.loads(line) for line in audit_path.read_text(encoding="utf-8").splitlines()]
            self.assertTrue(any(e.get("action") == "task.completed" for e in events))


if __name__ == "__main__":
    unittest.main()
