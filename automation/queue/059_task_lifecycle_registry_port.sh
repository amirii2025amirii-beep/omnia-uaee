#!/usr/bin/env bash
# 059 (self-contained): port the legacy SQLite task registry
# (jarvis/trust/task_registry_v1.py, 341 lines, verbatim) into
# omnia_dev_engine/trust_core_v1/task_lifecycle_registry_v1.py + its
# 14-test suite port. Pilot step of the gradual-merge plan
# (docs/OMNIA_LEGACY_TREE_DISPOSITION_20261229.md). Divergence report:
# three task-registry contracts coexist in this repo (task_registry.py
# in-memory 7-state, governed_task_registry.py JSONL hash-chained
# 4-state, legacy SQLite 12-state) - collision on name/API, so the
# legacy contract is ported under a NEW module name, NOT merged.
# Artifacts (code + tests; trust_core_v1/ and its empty __init__.py
# already exist - this step creates NO new directory):
#   omnia_dev_engine/trust_core_v1/task_lifecycle_registry_v1.py  (11701 bytes, provenance header + verbatim legacy code)
#   tests/test_task_lifecycle_registry_v1.py  (4389 bytes, same 14 tests, import target swapped)
# The deprecated legacy files jarvis/trust/task_registry_v1.py and
# tests/test_task_registry_v1.py stay untouched.
# Both .new files written AND checksum-gated BEFORE any mv; on any
# failure every .new is removed and nothing is moved. Idempotent
# (059_ALREADY_PRESENT), partial-state guard like 042-058. Post-apply
# invariant gate: inventory must be 150 files / 997 tests / 11 mocks.
# Anchor: 28406f4 (queue steps 042..058; step 058 = GIU doc + status map
# 20261230 + .gitignore quarantine guards).
D1="omnia_dev_engine/trust_core_v1/task_lifecycle_registry_v1.py"
D2="tests/test_task_lifecycle_registry_v1.py"
D1_SHA="88c8b2b92ce39f53188965c1a109a475dd8c028522cea7892c93c016d92fcbc3"
D2_SHA="6a1eb297fccf3e199f832630d93165e6131359fdb9c79f7a1f8e2501a1afb319"
if [ -f "$D1" ] && [ -f "$D2" ] && echo "$D1_SHA  $D1" | sha256sum -c - >/dev/null 2>&1 && echo "$D2_SHA  $D2" | sha256sum -c - >/dev/null 2>&1; then echo "059_ALREADY_PRESENT"; exit 0; fi
rm -f "$D1.new" "$D2.new"
if [ -f "$D1" ] || [ -f "$D2" ] || [ -f "$D1.new" ] || [ -f "$D2.new" ]; then echo "059_PARTIAL_STATE_FAIL_STOP"; exit 1; fi
cat > "$D1.new" <<'P59MOD'
"""Task lifecycle registry v1 - faithful port of the legacy
jarvis/trust/task_registry_v1.py into omnia_dev_engine.trust_core_v1
(OMNIA queue step 059, following docs/OMNIA_LEGACY_TREE_DISPOSITION_20261229.md
"gradual merge" plan and the pilot divergence report recorded in the
2026-12-30 session).

Port contract (verbatim from the legacy module, deliberately NOT merged
into task_registry.py or governed_task_registry.py - three different
contracts coexist, see the divergence report):
  - SQLite-backed, explicit db_path (default: <repo>/data/omnia_trust_core_v1.db)
  - 12-state machine (RECEIVED..UNKNOWN) with the legacy TRANSITIONS map
  - append-only event history (TASK_REGISTERED / TASK_UPDATED /
    TASK_STATE_TRANSITION) exposed via get_history()
  - legacy exception hierarchy and error codes preserved verbatim

The legacy jarvis tree stays untouched (zero runtime coupling).
"""

import json
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
from contextlib import contextmanager


class TaskRegistryError(Exception):
    pass


class DuplicateTaskError(TaskRegistryError):
    pass


class TaskNotFoundError(TaskRegistryError):
    pass


class InvalidTaskTransition(TaskRegistryError):
    pass


class TaskRegistry:
    SCHEMA_VERSION = "1.0"

    STATES = {
        "UNKNOWN",
        "RECEIVED",
        "PLANNED",
        "AUTHORIZED",
        "RUNNING",
        "VALIDATING",
        "COMPLETED",
        "NEEDS_APPROVAL",
        "BLOCKED",
        "FAILED",
        "ROLLED_BACK",
        "CANCELLED",
    }

    TRANSITIONS = {
        "RECEIVED": {"PLANNED", "BLOCKED", "CANCELLED"},
        "PLANNED": {
            "AUTHORIZED", "NEEDS_APPROVAL", "BLOCKED", "CANCELLED"
        },
        "AUTHORIZED": {"RUNNING", "BLOCKED", "CANCELLED"},
        "RUNNING": {
            "VALIDATING", "FAILED", "ROLLED_BACK", "CANCELLED"
        },
        "VALIDATING": {
            "COMPLETED", "FAILED", "ROLLED_BACK", "BLOCKED"
        },
        "NEEDS_APPROVAL": {"AUTHORIZED", "BLOCKED", "CANCELLED"},
        "BLOCKED": {"PLANNED", "CANCELLED"},
        "FAILED": set(),
        "ROLLED_BACK": set(),
        "COMPLETED": set(),
        "CANCELLED": set(),
        "UNKNOWN": set(),
    }

    def __init__(self, db_path=None):
        if db_path is None:
            root = Path(__file__).resolve().parents[2]
            db_path = root / "data" / "omnia_trust_core_v1.db"

        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @staticmethod
    def _now():
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _validate_text(value, field):
        if not isinstance(value, str) or not value.strip():
            raise TaskRegistryError(f"INVALID_{field.upper()}")
        if value != value.strip():
            raise TaskRegistryError(f"INVALID_{field.upper()}")
        return value

    def _connect(self):
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=10,
            isolation_level=None,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 10000")
        return conn

    @contextmanager
    def _transaction(self):
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _initialize(self):
        with self._connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS omnia_trust_tasks_v1 (
                    task_id TEXT PRIMARY KEY,
                    objective TEXT NOT NULL,
                    requesting_agent_id TEXT NOT NULL,
                    state TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    schema_version TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS omnia_trust_task_events_v1 (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    previous_state TEXT,
                    new_state TEXT,
                    actor TEXT NOT NULL,
                    reason TEXT,
                    event_timestamp TEXT NOT NULL,
                    FOREIGN KEY(task_id)
                        REFERENCES omnia_trust_tasks_v1(task_id)
                );

                CREATE INDEX IF NOT EXISTS
                    idx_omnia_task_events_task_id
                ON omnia_trust_task_events_v1(task_id);
            """)

    @staticmethod
    def _row_to_dict(row):
        if row is None:
            return None
        result = dict(row)
        result["metadata"] = json.loads(result.pop("metadata_json"))
        return result

    def register_task(
        self,
        task_id,
        objective,
        requesting_agent_id,
        state="RECEIVED",
        metadata=None,
    ):
        self._validate_text(task_id, "task_id")
        self._validate_text(objective, "objective")
        self._validate_text(requesting_agent_id, "requesting_agent_id")

        if state not in self.STATES:
            raise TaskRegistryError("INVALID_TASK_STATE")

        if metadata is None:
            metadata = {}
        if not isinstance(metadata, dict):
            raise TaskRegistryError("METADATA_MUST_BE_OBJECT")

        now = self._now()

        try:
            with self._transaction() as conn:
                conn.execute("""
                    INSERT INTO omnia_trust_tasks_v1 (
                        task_id, objective, requesting_agent_id,
                        state, metadata_json, created_at, updated_at,
                        schema_version
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    task_id, objective, requesting_agent_id,
                    state, json.dumps(metadata, sort_keys=True),
                    now, now, self.SCHEMA_VERSION,
                ))

                conn.execute("""
                    INSERT INTO omnia_trust_task_events_v1 (
                        task_id, event_type, previous_state,
                        new_state, actor, reason, event_timestamp
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    task_id, "TASK_REGISTERED", None, state,
                    requesting_agent_id, None, now,
                ))

        except sqlite3.IntegrityError as exc:
            raise DuplicateTaskError(task_id) from exc

        return self.get_task(task_id)

    def get_task(self, task_id):
        with self._connect() as conn:
            row = conn.execute("""
                SELECT * FROM omnia_trust_tasks_v1
                WHERE task_id = ?
            """, (task_id,)).fetchone()

        if row is None:
            raise TaskNotFoundError(task_id)
        return self._row_to_dict(row)

    def list_tasks(self, state=None, limit=100):
        if not isinstance(limit, int) or isinstance(limit, bool):
            raise TaskRegistryError("INVALID_LIMIT")
        if limit < 1 or limit > 1000:
            raise TaskRegistryError("LIMIT_OUT_OF_RANGE")
        if state is not None and state not in self.STATES:
            raise TaskRegistryError("INVALID_TASK_STATE")

        with self._connect() as conn:
            if state is None:
                rows = conn.execute("""
                    SELECT * FROM omnia_trust_tasks_v1
                    ORDER BY created_at, task_id LIMIT ?
                """, (limit,)).fetchall()
            else:
                rows = conn.execute("""
                    SELECT * FROM omnia_trust_tasks_v1
                    WHERE state = ?
                    ORDER BY created_at, task_id LIMIT ?
                """, (state, limit)).fetchall()

        return [self._row_to_dict(row) for row in rows]

    def update_task(self, task_id, objective=None, metadata=None):
        if objective is None and metadata is None:
            raise TaskRegistryError("NO_UPDATE_FIELDS")

        with self._transaction() as conn:
            row = conn.execute("""
                SELECT * FROM omnia_trust_tasks_v1
                WHERE task_id = ?
            """, (task_id,)).fetchone()

            if row is None:
                raise TaskNotFoundError(task_id)

            new_objective = row["objective"]
            new_metadata = json.loads(row["metadata_json"])

            if objective is not None:
                new_objective = self._validate_text(
                    objective, "objective"
                )

            if metadata is not None:
                if not isinstance(metadata, dict):
                    raise TaskRegistryError("METADATA_MUST_BE_OBJECT")
                new_metadata = metadata

            now = self._now()

            conn.execute("""
                UPDATE omnia_trust_tasks_v1
                SET objective = ?, metadata_json = ?, updated_at = ?
                WHERE task_id = ?
            """, (
                new_objective,
                json.dumps(new_metadata, sort_keys=True),
                now,
                task_id,
            ))

            conn.execute("""
                INSERT INTO omnia_trust_task_events_v1 (
                    task_id, event_type, previous_state,
                    new_state, actor, reason, event_timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                task_id, "TASK_UPDATED", row["state"],
                row["state"], "registry", None, now,
            ))

        return self.get_task(task_id)

    def transition_task(
        self, task_id, new_state, actor="registry", reason=None
    ):
        self._validate_text(actor, "actor")

        if reason is not None:
            self._validate_text(reason, "reason")

        if new_state not in self.STATES:
            raise InvalidTaskTransition("UNKNOWN_TARGET_STATE")

        with self._transaction() as conn:
            row = conn.execute("""
                SELECT state FROM omnia_trust_tasks_v1
                WHERE task_id = ?
            """, (task_id,)).fetchone()

            if row is None:
                raise TaskNotFoundError(task_id)

            old_state = row["state"]

            if new_state not in self.TRANSITIONS[old_state]:
                raise InvalidTaskTransition(
                    f"{old_state} -> {new_state}"
                )

            now = self._now()

            conn.execute("""
                UPDATE omnia_trust_tasks_v1
                SET state = ?, updated_at = ?
                WHERE task_id = ?
            """, (new_state, now, task_id))

            conn.execute("""
                INSERT INTO omnia_trust_task_events_v1 (
                    task_id, event_type, previous_state,
                    new_state, actor, reason, event_timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                task_id, "TASK_STATE_TRANSITION",
                old_state, new_state, actor, reason, now,
            ))

        return self.get_task(task_id)

    def get_history(self, task_id):
        self.get_task(task_id)

        with self._connect() as conn:
            rows = conn.execute("""
                SELECT * FROM omnia_trust_task_events_v1
                WHERE task_id = ?
                ORDER BY event_id
            """, (task_id,)).fetchall()

        return [dict(row) for row in rows]
P59MOD
cat > "$D2.new" <<'P59TST'
# Port of the 14-test suite from the DEPRECATED tests/test_task_registry_v1.py
# (OMNIA queue step 059, 2026-12-30). Same test names and behavior; only the
# import target changed to the new omnia_dev_engine home. The deprecated legacy
# test file stays untouched per docs/OMNIA_LEGACY_TREE_DISPOSITION_20261229.md.

# Gradual merge into omnia_dev_engine is planned (queue step 056). Do NOT extend this file.
import tempfile
import unittest
from pathlib import Path

from omnia_dev_engine.trust_core_v1.task_lifecycle_registry_v1 import (
    TaskRegistry,
    TaskRegistryError,
    DuplicateTaskError,
    TaskNotFoundError,
    InvalidTaskTransition,
)


class TaskRegistryTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "task_test.db"
        self.registry = TaskRegistry(self.db_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def register(self, task_id="task-001", **kwargs):
        defaults = {
            "task_id": task_id,
            "objective": "Test objective",
            "requesting_agent_id": "agent-001",
        }
        defaults.update(kwargs)
        return self.registry.register_task(**defaults)

    def test_registration(self):
        task = self.register()
        self.assertEqual(task["state"], "RECEIVED")

    def test_duplicate_task_rejected(self):
        self.register()
        with self.assertRaises(DuplicateTaskError):
            self.register()

    def test_retrieval(self):
        self.register()
        self.assertEqual(
            self.registry.get_task("task-001")["objective"],
            "Test objective",
        )

    def test_listing(self):
        self.register("task-001")
        self.register("task-002")
        self.assertEqual(len(self.registry.list_tasks()), 2)

    def test_state_filter(self):
        self.register("task-001")
        self.register("task-002", state="UNKNOWN")
        self.assertEqual(
            len(self.registry.list_tasks(state="UNKNOWN")), 1
        )

    def test_update_objective_and_metadata(self):
        self.register()
        updated = self.registry.update_task(
            "task-001",
            objective="Updated objective",
            metadata={"priority": "high"},
        )
        self.assertEqual(updated["objective"], "Updated objective")
        self.assertEqual(updated["metadata"]["priority"], "high")

    def test_valid_state_transition(self):
        self.register()
        result = self.registry.transition_task("task-001", "PLANNED")
        self.assertEqual(result["state"], "PLANNED")

    def test_invalid_state_transition_rejected(self):
        self.register()
        with self.assertRaises(InvalidTaskTransition):
            self.registry.transition_task("task-001", "COMPLETED")

    def test_unknown_state_preserved(self):
        self.register(state="UNKNOWN")
        self.assertEqual(
            self.registry.get_task("task-001")["state"], "UNKNOWN"
        )
        with self.assertRaises(InvalidTaskTransition):
            self.registry.transition_task("task-001", "PLANNED")

    def test_authorized_state_is_not_authorization_proof(self):
        self.register(state="PLANNED")
        result = self.registry.transition_task(
            "task-001", "AUTHORIZED"
        )
        self.assertEqual(result["state"], "AUTHORIZED")
        self.assertNotIn("authorization_proof", result)

    def test_event_history(self):
        self.register()
        self.registry.transition_task("task-001", "PLANNED")
        history = self.registry.get_history("task-001")
        event_types = [event["event_type"] for event in history]
        self.assertIn("TASK_REGISTERED", event_types)
        self.assertIn("TASK_STATE_TRANSITION", event_types)

    def test_persistence_across_instances(self):
        self.register()
        second = TaskRegistry(self.db_path)
        self.assertEqual(
            second.get_task("task-001")["task_id"], "task-001"
        )

    def test_missing_task_rejected(self):
        with self.assertRaises(TaskNotFoundError):
            self.registry.get_task("missing-task")

    def test_invalid_metadata_rejected(self):
        with self.assertRaises(TaskRegistryError):
            self.register(metadata=["not", "an", "object"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
P59TST
echo "$D1_SHA  $D1.new" | sha256sum -c - >/dev/null 2>&1 || { echo "059_MODULE_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new"; exit 1; }
echo "$D2_SHA  $D2.new" | sha256sum -c - >/dev/null 2>&1 || { echo "059_TESTS_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new"; exit 1; }
mv "$D1.new" "$D1"
mv "$D2.new" "$D2"
python tools/test_inventory.py | python3 -c "
import json, sys
d = json.load(sys.stdin)
t = d['totals']
ok = (t['files'] == 150 and t['tests'] == 997 and t['mock_call_sites'] == 11)
if not ok:
    print('059_INVARIANT_FAIL: total=%d/%d/%d' % (t['files'], t['tests'], t['mock_call_sites']))
    sys.exit(1)
print('059_INVARIANT_OK: 150/997/11 (port step: +1 test file, +14 tests)')
" || { echo "059_INVARIANT_GATE_FAIL"; exit 1; }
echo "059_MODULE_OK"
echo "059_TESTS_OK"
echo "059_APPLIED"
