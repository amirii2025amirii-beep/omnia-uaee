import json, hashlib
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

class AuditLog:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
    def record(self, action, task_id=None, actor="system", decision="INFO", details=None):
        safe = details or {}
        raw = json.dumps(safe, sort_keys=True, ensure_ascii=False, default=str)
        event = {
            "event_id": str(uuid4()),
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "task_id": task_id, "actor": actor, "action": action,
            "decision": decision,
            "details_digest": hashlib.sha256(raw.encode()).hexdigest()
        }
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
        return event
