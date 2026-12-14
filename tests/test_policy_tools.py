import tempfile, unittest
from pathlib import Path
from jarvis.core.audit import AuditLog
from jarvis.tools.broker import ToolBroker
class ToolTests(unittest.TestCase):
    def test_workspace_write_read(self):
        with tempfile.TemporaryDirectory() as d:
            b=ToolBroker(Path(d)/"ws", AuditLog(Path(d)/"audit.jsonl"))
            b.write_text("note.txt","hello")
            self.assertEqual(b.read_text("note.txt"),"hello")
    def test_path_escape(self):
        with tempfile.TemporaryDirectory() as d:
            b=ToolBroker(Path(d)/"ws", AuditLog(Path(d)/"audit.jsonl"))
            with self.assertRaises(PermissionError): b.write_text("../escape.txt","x")
    def test_shell_denied(self):
        with tempfile.TemporaryDirectory() as d:
            b=ToolBroker(Path(d)/"ws", AuditLog(Path(d)/"audit.jsonl"))
            with self.assertRaises(PermissionError): b.execute_shell("echo unsafe")
if __name__ == "__main__": unittest.main()
