# DEPRECATED (OMNIA queue step 055, Phase 94M Phase 2, 2026-12-29):
# jarvis-legacy tree test - kept as-is per docs/OMNIA_LEGACY_TREE_DISPOSITION_20261229.md.
# Gradual merge into omnia_dev_engine is planned (queue step 056). Do NOT extend this file.
import unittest
from jarvis.core.states import transition, TaskState
class StateTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(transition(TaskState.RECEIVED, TaskState.PLANNED), TaskState.PLANNED)
    def test_invalid(self):
        with self.assertRaises(ValueError):
            transition(TaskState.RECEIVED, TaskState.COMPLETED)
if __name__ == "__main__": unittest.main()
