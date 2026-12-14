from pathlib import Path
from jarvis.security.policy import PolicyEngine, Decision

class ToolBroker:
    def __init__(self, workspace, audit):
        self.workspace = Path(workspace).resolve()
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.policy, self.audit = PolicyEngine(), audit
    def _safe_path(self, relative):
        candidate = (self.workspace / relative).resolve()
        if candidate != self.workspace and self.workspace not in candidate.parents:
            raise PermissionError("Path escapes JARVIS workspace")
        return candidate
    def write_text(self, relative, content):
        decision = self.policy.evaluate("workspace.write")
        if decision != Decision.ALLOW:
            self.audit.record("workspace.write", decision=decision.value)
            raise PermissionError(decision.value)
        if not isinstance(content, str) or len(content.encode("utf-8")) > 100_000:
            raise ValueError("Content must be text and <=100KB")
        path = self._safe_path(relative)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        self.audit.record("workspace.write", decision="ALLOW", details={"path": str(path.relative_to(self.workspace))})
        return str(path)
    def read_text(self, relative):
        decision = self.policy.evaluate("workspace.read")
        if decision != Decision.ALLOW:
            raise PermissionError(decision.value)
        path = self._safe_path(relative)
        if not path.is_file(): raise FileNotFoundError(relative)
        self.audit.record("workspace.read", decision="ALLOW", details={"path": str(path.relative_to(self.workspace))})
        return path.read_text(encoding="utf-8")
    def execute_shell(self, command):
        self.audit.record("shell.execute", decision="DENY")
        raise PermissionError("Arbitrary shell execution is disabled")
