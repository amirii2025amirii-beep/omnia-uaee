import sqlite3
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4

class MemoryStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as c:
            c.executescript('''
            PRAGMA foreign_keys=ON;
            CREATE TABLE IF NOT EXISTS tasks(
              task_id TEXT PRIMARY KEY, objective TEXT NOT NULL,
              state TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS task_events(
              id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT NOT NULL,
              old_state TEXT, new_state TEXT NOT NULL, created_at TEXT NOT NULL,
              FOREIGN KEY(task_id) REFERENCES tasks(task_id)
            );
            CREATE TABLE IF NOT EXISTS memories(
              id INTEGER PRIMARY KEY AUTOINCREMENT, content TEXT NOT NULL,
              created_at TEXT NOT NULL
            );
            ''')
    def connect(self):
        c = sqlite3.connect(self.path)
        c.row_factory = sqlite3.Row
        return c
    @staticmethod
    def now():
        return datetime.now(timezone.utc).isoformat()
    def create_task(self, objective):
        tid, now = str(uuid4()), self.now()
        with self.connect() as c:
            c.execute("INSERT INTO tasks VALUES(?,?,?,?,?)",
                      (tid, objective, "RECEIVED", now, now))
            c.execute("INSERT INTO task_events(task_id,old_state,new_state,created_at) VALUES(?,?,?,?)",
                      (tid, None, "RECEIVED", now))
        return tid
    def set_state(self, task_id, state):
        now = self.now()
        with self.connect() as c:
            row = c.execute("SELECT state FROM tasks WHERE task_id=?", (task_id,)).fetchone()
            if row is None: raise KeyError(task_id)
            old = row["state"]
            c.execute("UPDATE tasks SET state=?,updated_at=? WHERE task_id=?", (state, now, task_id))
            c.execute("INSERT INTO task_events(task_id,old_state,new_state,created_at) VALUES(?,?,?,?)",
                      (task_id, old, state, now))
        return old
    def get_task(self, task_id):
        with self.connect() as c:
            row = c.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
            return dict(row) if row else None
