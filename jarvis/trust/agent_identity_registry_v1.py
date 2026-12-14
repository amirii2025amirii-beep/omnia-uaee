"""OMNIA Trust Core v1 — Independent Agent Identity Registry.

Additive module. Uses a dedicated SQLite database.
Registration does not grant execution permission.
This module does not authenticate external identities.
"""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SCHEMA_VERSION = 1

AGENT_STATUSES = {"ACTIVE", "INACTIVE", "REVOKED"}
PERMISSION_DECISIONS = {"ALLOW", "DENY", "REQUIRE_APPROVAL"}


class RegistryError(ValueError):
    """Base exception for registry validation errors."""


class DuplicateAgentError(RegistryError):
    pass


class AgentNotFoundError(RegistryError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _identifier(value: Any, field: str) -> str:
    if (
        not isinstance(value, str)
        or not value
        or value != value.strip()
        or any(ord(char) < 32 for char in value)
    ):
        raise RegistryError(f"INVALID_IDENTIFIER:{field}")
    return value


def _text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise RegistryError(f"INVALID_TEXT:{field}")
    return value.strip()


def _string_list(value: Any, field: str) -> list[str]:
    if not isinstance(value, (list, tuple)):
        raise RegistryError(f"INVALID_LIST:{field}")

    result = []
    for item in value:
        result.append(_identifier(item, field))

    if len(result) != len(set(result)):
        raise RegistryError(f"DUPLICATE_ITEM:{field}")

    return result


def _json(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


class AgentIdentityRegistry:
    """Persistent identity and metadata registry.

    Permission metadata is not proof of authorization.
    No execution permission is granted by registration.
    """

    def __init__(self, db_path=None):
        project_root = Path(__file__).resolve().parents[2]
        self.db_path = Path(
            db_path or project_root / "data" / "omnia_trust_core_v1.db"
        )
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self):
        connection = sqlite3.connect(
            str(self.db_path),
            timeout=15,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 15000")
        return connection

    def _initialize(self):
        connection = self._connect()
        try:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS trust_schema_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS trust_agents (
                    agent_id TEXT PRIMARY KEY,
                    agent_name TEXT NOT NULL,
                    agent_type TEXT NOT NULL,
                    provider_id TEXT,
                    model_id TEXT,
                    model_version TEXT,
                    runtime_environment TEXT NOT NULL,
                    delegation_scope TEXT NOT NULL,
                    status TEXT NOT NULL,
                    provenance TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS trust_capabilities (
                    capability_id TEXT NOT NULL,
                    version TEXT NOT NULL,
                    description TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (capability_id, version)
                );

                CREATE TABLE IF NOT EXISTS trust_agent_capabilities (
                    agent_id TEXT NOT NULL,
                    capability_id TEXT NOT NULL,
                    version TEXT NOT NULL,
                    PRIMARY KEY (agent_id, capability_id, version),
                    FOREIGN KEY (agent_id)
                        REFERENCES trust_agents(agent_id),
                    FOREIGN KEY (capability_id, version)
                        REFERENCES trust_capabilities(capability_id, version)
                );

                CREATE TABLE IF NOT EXISTS trust_agent_permissions (
                    agent_id TEXT NOT NULL,
                    permission TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (agent_id, permission),
                    FOREIGN KEY (agent_id)
                        REFERENCES trust_agents(agent_id)
                );

                CREATE TABLE IF NOT EXISTS trust_delegations (
                    delegation_id TEXT PRIMARY KEY,
                    parent_agent_id TEXT NOT NULL,
                    delegated_agent_id TEXT NOT NULL,
                    delegation_scope TEXT NOT NULL,
                    delegation_timestamp TEXT NOT NULL,
                    delegation_status TEXT NOT NULL,
                    FOREIGN KEY (parent_agent_id)
                        REFERENCES trust_agents(agent_id),
                    FOREIGN KEY (delegated_agent_id)
                        REFERENCES trust_agents(agent_id)
                );

                CREATE TABLE IF NOT EXISTS trust_identity_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    agent_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    event_timestamp TEXT NOT NULL,
                    event_data TEXT NOT NULL,
                    FOREIGN KEY (agent_id)
                        REFERENCES trust_agents(agent_id)
                );

                CREATE INDEX IF NOT EXISTS idx_trust_events_agent
                    ON trust_identity_events(agent_id, event_id);

                CREATE INDEX IF NOT EXISTS idx_trust_delegations_parent
                    ON trust_delegations(parent_agent_id);
            """)

            connection.execute(
                "BEGIN IMMEDIATE"
            )
            row = connection.execute(
                "SELECT value FROM trust_schema_meta WHERE key = ?",
                ("schema_version",),
            ).fetchone()

            if row is None:
                connection.execute(
                    "INSERT INTO trust_schema_meta(key, value) VALUES(?, ?)",
                    ("schema_version", str(SCHEMA_VERSION)),
                )
            elif row["value"] != str(SCHEMA_VERSION):
                raise RegistryError("UNSUPPORTED_DATABASE_SCHEMA_VERSION")

            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    def _event(self, connection, agent_id, event_type, event_data):
        connection.execute(
            """
            INSERT INTO trust_identity_events
                (agent_id, event_type, event_timestamp, event_data)
            VALUES (?, ?, ?, ?)
            """,
            (agent_id, event_type, _now(), _json(event_data)),
        )

    def register_agent(
        self,
        *,
        agent_id,
        agent_name,
        agent_type,
        runtime_environment,
        provider_id=None,
        model_id=None,
        model_version=None,
        capabilities=(),
        permissions=(),
        delegation_scope=(),
        provenance=(),
    ):
        agent_id = _identifier(agent_id, "agent_id")
        agent_name = _text(agent_name, "agent_name")
        agent_type = _text(agent_type, "agent_type")
        runtime_environment = _text(
            runtime_environment, "runtime_environment"
        )

        for field, value in (
            ("provider_id", provider_id),
            ("model_id", model_id),
            ("model_version", model_version),
        ):
            if value is not None:
                _identifier(value, field)

        capabilities = _string_list(capabilities, "capabilities")
        permissions = _string_list(permissions, "permissions")
        delegation_scope = _string_list(
            delegation_scope, "delegation_scope"
        )
        provenance = _string_list(provenance, "provenance")

        created = _now()
        connection = self._connect()

        try:
            connection.execute("BEGIN IMMEDIATE")

            existing = connection.execute(
                "SELECT 1 FROM trust_agents WHERE agent_id = ?",
                (agent_id,),
            ).fetchone()

            if existing:
                raise DuplicateAgentError("DUPLICATE_AGENT_ID")

            connection.execute(
                """
                INSERT INTO trust_agents (
                    agent_id, agent_name, agent_type,
                    provider_id, model_id, model_version,
                    runtime_environment, delegation_scope,
                    status, provenance, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    agent_id, agent_name, agent_type,
                    provider_id, model_id, model_version,
                    runtime_environment, _json(delegation_scope),
                    "ACTIVE", _json(provenance), created, created,
                ),
            )

            # Capabilities must already exist in the capability registry.
            for capability in capabilities:
                row = connection.execute(
                    """
                    SELECT 1 FROM trust_capabilities
                    WHERE capability_id = ? AND status = 'ACTIVE'
                    ORDER BY created_at DESC LIMIT 1
                    """,
                    (capability,),
                ).fetchone()

                if row is None:
                    raise RegistryError(
                        f"UNKNOWN_CAPABILITY:{capability}"
                    )

                version_row = connection.execute(
                    """
                    SELECT version FROM trust_capabilities
                    WHERE capability_id = ? AND status = 'ACTIVE'
                    ORDER BY created_at DESC LIMIT 1
                    """,
                    (capability,),
                ).fetchone()

                connection.execute(
                    """
                    INSERT INTO trust_agent_capabilities
                        (agent_id, capability_id, version)
                    VALUES (?, ?, ?)
                    """,
                    (agent_id, capability, version_row["version"]),
                )

            # Registration records declarations as DENY.
            # Explicit permission decisions require set_permission().
            for permission in permissions:
                connection.execute(
                    """
                    INSERT INTO trust_agent_permissions
                        (agent_id, permission, decision, updated_at)
                    VALUES (?, ?, 'DENY', ?)
                    """,
                    (agent_id, permission, created),
                )

            self._event(
                connection,
                agent_id,
                "AGENT_REGISTERED",
                {
                    "agent_type": agent_type,
                    "declared_permissions_defaulted_to": "DENY",
                    "capabilities": capabilities,
                },
            )

            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

        return self.get_agent(agent_id)

    def get_agent(self, agent_id):
        agent_id = _identifier(agent_id, "agent_id")
        connection = self._connect()
        try:
            row = connection.execute(
                "SELECT * FROM trust_agents WHERE agent_id = ?",
                (agent_id,),
            ).fetchone()

            if row is None:
                raise AgentNotFoundError("AGENT_NOT_FOUND")

            result = dict(row)
            result["delegation_scope"] = json.loads(
                result["delegation_scope"]
            )
            result["provenance"] = json.loads(result["provenance"])

            result["capabilities"] = [
                dict(item) for item in connection.execute(
                    """
                    SELECT capability_id, version
                    FROM trust_agent_capabilities
                    WHERE agent_id = ?
                    ORDER BY capability_id
                    """,
                    (agent_id,),
                ).fetchall()
            ]

            result["permissions"] = [
                dict(item) for item in connection.execute(
                    """
                    SELECT permission, decision, updated_at
                    FROM trust_agent_permissions
                    WHERE agent_id = ?
                    ORDER BY permission
                    """,
                    (agent_id,),
                ).fetchall()
            ]

            return result
        finally:
            connection.close()

    def list_agents(self, include_inactive=True):
        connection = self._connect()
        try:
            if include_inactive:
                rows = connection.execute(
                    "SELECT agent_id FROM trust_agents ORDER BY agent_id"
                ).fetchall()
            else:
                rows = connection.execute(
                    """
                    SELECT agent_id FROM trust_agents
                    WHERE status = 'ACTIVE'
                    ORDER BY agent_id
                    """
                ).fetchall()

            return [self.get_agent(row["agent_id"]) for row in rows]
        finally:
            connection.close()

    def update_agent(self, agent_id, **changes):
        agent_id = _identifier(agent_id, "agent_id")
        allowed = {
            "agent_name",
            "agent_type",
            "runtime_environment",
            "provider_id",
            "model_id",
            "model_version",
            "delegation_scope",
            "provenance",
        }

        if not changes or set(changes) - allowed:
            raise RegistryError("INVALID_UPDATE_FIELDS")

        normalized = {}
        for field, value in changes.items():
            if field in {"delegation_scope", "provenance"}:
                normalized[field] = _json(
                    _string_list(value, field)
                )
            elif value is None and field in {
                "provider_id", "model_id", "model_version"
            }:
                normalized[field] = None
            elif field in {
                "provider_id", "model_id", "model_version"
            }:
                normalized[field] = _identifier(value, field)
            else:
                normalized[field] = _text(value, field)

        normalized["updated_at"] = _now()
        assignments = ", ".join(
            f"{field} = ?" for field in normalized
        )

        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.execute(
                f"UPDATE trust_agents SET {assignments} WHERE agent_id = ?",
                (*normalized.values(), agent_id),
            )

            if cursor.rowcount != 1:
                raise AgentNotFoundError("AGENT_NOT_FOUND")

            self._event(
                connection, agent_id, "AGENT_UPDATED",
                {"changed_fields": sorted(changes)},
            )
            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

        return self.get_agent(agent_id)

    def deactivate_agent(self, agent_id):
        return self._change_status(agent_id, "INACTIVE")

    def _change_status(self, agent_id, status):
        agent_id = _identifier(agent_id, "agent_id")
        if status not in AGENT_STATUSES:
            raise RegistryError("INVALID_AGENT_STATUS")

        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.execute(
                """
                UPDATE trust_agents
                SET status = ?, updated_at = ?
                WHERE agent_id = ?
                """,
                (status, _now(), agent_id),
            )

            if cursor.rowcount != 1:
                raise AgentNotFoundError("AGENT_NOT_FOUND")

            self._event(
                connection, agent_id, "AGENT_STATUS_CHANGED",
                {"status": status},
            )
            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

        return self.get_agent(agent_id)

    def register_capability(
        self, capability_id, version, description, status="ACTIVE"
    ):
        capability_id = _identifier(capability_id, "capability_id")
        version = _identifier(version, "version")
        description = _text(description, "description")

        if status not in {"ACTIVE", "INACTIVE", "DEPRECATED"}:
            raise RegistryError("INVALID_CAPABILITY_STATUS")

        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """
                INSERT INTO trust_capabilities
                    (capability_id, version, description, status, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (capability_id, version, description, status, _now()),
            )
            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

        return self.get_capability(capability_id, version)

    def get_capability(self, capability_id, version):
        connection = self._connect()
        try:
            row = connection.execute(
                """
                SELECT * FROM trust_capabilities
                WHERE capability_id = ? AND version = ?
                """,
                (capability_id, version),
            ).fetchone()
            return dict(row) if row else None
        finally:
            connection.close()

    def set_permission(self, agent_id, permission, decision):
        agent_id = _identifier(agent_id, "agent_id")
        permission = _identifier(permission, "permission")

        if decision not in PERMISSION_DECISIONS:
            raise RegistryError("INVALID_PERMISSION_DECISION")

        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            agent = connection.execute(
                "SELECT status FROM trust_agents WHERE agent_id = ?",
                (agent_id,),
            ).fetchone()

            if agent is None:
                raise AgentNotFoundError("AGENT_NOT_FOUND")

            if agent["status"] != "ACTIVE" and decision == "ALLOW":
                raise RegistryError("INACTIVE_AGENT_CANNOT_RECEIVE_ALLOW")

            connection.execute(
                """
                INSERT INTO trust_agent_permissions
                    (agent_id, permission, decision, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(agent_id, permission)
                DO UPDATE SET
                    decision = excluded.decision,
                    updated_at = excluded.updated_at
                """,
                (agent_id, permission, decision, _now()),
            )

            self._event(
                connection, agent_id, "PERMISSION_CHANGED",
                {"permission": permission, "decision": decision},
            )
            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

        return self.get_agent(agent_id)["permissions"]

    def check_permission(self, agent_id, permission):
        agent_id = _identifier(agent_id, "agent_id")
        permission = _identifier(permission, "permission")

        connection = self._connect()
        try:
            agent = connection.execute(
                "SELECT status FROM trust_agents WHERE agent_id = ?",
                (agent_id,),
            ).fetchone()

            if agent is None or agent["status"] != "ACTIVE":
                return "DENY"

            row = connection.execute(
                """
                SELECT decision FROM trust_agent_permissions
                WHERE agent_id = ? AND permission = ?
                """,
                (agent_id, permission),
            ).fetchone()

            return row["decision"] if row else "DENY"
        finally:
            connection.close()

    def delegate(
        self,
        *,
        delegation_id,
        parent_agent_id,
        delegated_agent_id,
        delegation_scope,
    ):
        delegation_id = _identifier(delegation_id, "delegation_id")
        parent_agent_id = _identifier(
            parent_agent_id, "parent_agent_id"
        )
        delegated_agent_id = _identifier(
            delegated_agent_id, "delegated_agent_id"
        )
        scope = _string_list(delegation_scope, "delegation_scope")

        if parent_agent_id == delegated_agent_id:
            raise RegistryError("SELF_DELEGATION_NOT_ALLOWED")

        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")

            parent = connection.execute(
                """
                SELECT status, delegation_scope
                FROM trust_agents WHERE agent_id = ?
                """,
                (parent_agent_id,),
            ).fetchone()

            child = connection.execute(
                "SELECT status FROM trust_agents WHERE agent_id = ?",
                (delegated_agent_id,),
            ).fetchone()

            if parent is None or child is None:
                raise AgentNotFoundError("DELEGATION_AGENT_NOT_FOUND")

            if parent["status"] != "ACTIVE" or child["status"] != "ACTIVE":
                raise RegistryError("INACTIVE_AGENT_DELEGATION")

            parent_scope = set(json.loads(parent["delegation_scope"]))

            if not set(scope).issubset(parent_scope):
                raise RegistryError("DELEGATION_SCOPE_EXCEEDS_PARENT")

            timestamp = _now()
            connection.execute(
                """
                INSERT INTO trust_delegations (
                    delegation_id, parent_agent_id, delegated_agent_id,
                    delegation_scope, delegation_timestamp,
                    delegation_status
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    delegation_id, parent_agent_id, delegated_agent_id,
                    _json(scope), timestamp, "ACTIVE",
                ),
            )

            self._event(
                connection, parent_agent_id, "DELEGATION_CREATED",
                {
                    "delegation_id": delegation_id,
                    "delegated_agent_id": delegated_agent_id,
                    "delegation_scope": scope,
                },
            )
            self._event(
                connection, delegated_agent_id, "DELEGATION_RECEIVED",
                {
                    "delegation_id": delegation_id,
                    "parent_agent_id": parent_agent_id,
                    "delegation_scope": scope,
                },
            )
            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

        return {
            "delegation_id": delegation_id,
            "parent_agent_id": parent_agent_id,
            "delegated_agent_id": delegated_agent_id,
            "delegation_scope": scope,
            "delegation_timestamp": timestamp,
            "delegation_status": "ACTIVE",
        }

    def get_history(self, agent_id):
        agent_id = _identifier(agent_id, "agent_id")
        connection = self._connect()
        try:
            rows = connection.execute(
                """
                SELECT event_id, agent_id, event_type,
                       event_timestamp, event_data
                FROM trust_identity_events
                WHERE agent_id = ?
                ORDER BY event_id
                """,
                (agent_id,),
            ).fetchall()

            return [
                {
                    **dict(row),
                    "event_data": json.loads(row["event_data"]),
                }
                for row in rows
            ]
        finally:
            connection.close()
