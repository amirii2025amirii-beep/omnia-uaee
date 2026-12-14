import unittest
from jarvis.core.states import transition, TaskState
class StateTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(transition(TaskState.RECEIVED, TaskState.PLANNED), TaskState.PLANNED)
    def test_invalid(self):
        with self.assertRaises(ValueError):
            transition(TaskState.RECEIVED, TaskState.COMPLETED)
if __name__ == "__main__": unittest.main()
