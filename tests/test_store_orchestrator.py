# DEPRECATED (OMNIA queue step 055, Phase 94M Phase 2, 2026-12-29):
# jarvis-legacy tree test - kept as-is per docs/OMNIA_LEGACY_TREE_DISPOSITION_20261229.md.
# Gradual merge into omnia_dev_engine is planned (queue step 056). Do NOT extend this file.
import tempfile, unittest
from pathlib import Path
from jarvis.memory.store import MemoryStore
from jarvis.core.orchestrator import Orchestrator
class CoreTests(unittest.TestCase):
    def test_task_end_to_end_mock(self):
        with tempfile.TemporaryDirectory() as d:
            store=MemoryStore(Path(d)/"db.sqlite")
            result=Orchestrator(store,Path(d)).run_task("سلام")
            self.assertEqual(result["status"],"COMPLETED")
            self.assertTrue(result["mocked"])
            self.assertEqual(store.get_task(result["task_id"])["state"],"COMPLETED")
if __name__ == "__main__": unittest.main()
