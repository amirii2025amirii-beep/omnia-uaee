from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from omnia_dev_engine.trust_core_v1.universal_data_model import (
    _require_non_empty,
    _require_timestamp,
    canonical_digest,
)

ALLOWED_NODE_KINDS: tuple[str, ...] = ("LOCAL_NODE", "CLOUD_NODE")
ALLOWED_HEALTH_STATES: tuple[str, ...] = ("UNKNOWN", "HEALTHY", "DEGRADED", "OFFLINE")


@dataclass(frozen=True)
class MeshNodeSpec:
    node_id: str
    kind: str
    endpoint: str
    capabilities: tuple[str, ...]
    registered_at: str
    health_state: str = "UNKNOWN"
    last_checked_at: str | None = None
    latency_ms: float | None = None
    node_hash: str = field(init=False)

    def __post_init__(self) -> None:
        _require_non_empty(self.node_id, "node_id")
        nkind = self.kind.strip().upper()
        if nkind not in ALLOWED_NODE_KINDS:
            raise ValueError(f"Unsupported mesh node kind: {self.kind}")
        object.__setattr__(self, "kind", nkind)
        _require_non_empty(self.endpoint, "endpoint")
        _require_timestamp(self.registered_at, "registered_at")
        hstate = self.health_state.strip().upper()
        if hstate not in ALLOWED_HEALTH_STATES:
            raise ValueError(f"Unsupported health_state: {self.health_state}")
        object.__setattr__(self, "health_state", hstate)
        clean_caps = tuple(dict.fromkeys(c.strip().upper() for c in self.capabilities if c.strip()))
        object.__setattr__(self, "capabilities", clean_caps)
        payload = {
            "node_id": self.node_id,
            "kind": nkind,
            "endpoint": self.endpoint,
            "capabilities": list(clean_caps),
            "registered_at": self.registered_at,
            "health_state": hstate,
            "last_checked_at": self.last_checked_at,
            "latency_ms": self.latency_ms,
        }
        object.__setattr__(self, "node_hash", canonical_digest(payload))


@dataclass
class SelfHostedIntelligenceMesh:
    """Manages local and cloud execution nodes, health checks, and capability-aware routing."""

    _nodes: dict[str, MeshNodeSpec] = field(default_factory=dict)

    def register_node(self, node: MeshNodeSpec) -> MeshNodeSpec:
        if node.node_id in self._nodes:
            raise ValueError(f"Duplicate mesh node_id: {node.node_id}")
        self._nodes[node.node_id] = node
        return node

    def record_health_check(
        self,
        node_id: str,
        health_state: str,
        checked_at: str,
        latency_ms: float | None = None,
    ) -> MeshNodeSpec:
        _require_timestamp(checked_at, "checked_at")
        if node_id not in self._nodes:
            raise KeyError(f"Unknown mesh node_id: {node_id}")
        current = self._nodes[node_id]
        updated = MeshNodeSpec(
            node_id=current.node_id,
            kind=current.kind,
            endpoint=current.endpoint,
            capabilities=current.capabilities,
            registered_at=current.registered_at,
            health_state=health_state,
            last_checked_at=checked_at,
            latency_ms=latency_ms,
        )
        self._nodes[node_id] = updated
        return updated

    def select_node(
        self,
        required_capability: str,
        prefer_local: bool = True,
    ) -> dict[str, Any]:
        cap = required_capability.strip().upper()
        _require_non_empty(cap, "required_capability")

        eligible = [
            n
            for n in self._nodes.values()
            if cap in n.capabilities and n.health_state in {"HEALTHY", "DEGRADED"}
        ]
        if not eligible:
            return {
                "selected": False,
                "node_id": None,
                "reason": f"NO_ELIGIBLE_HEALTHY_NODE_FOR:{cap}",
                "verified": False,
            }

        def rank_key(n: MeshNodeSpec) -> tuple[int, int, float]:
            health_rank = 0 if n.health_state == "HEALTHY" else 1
            if prefer_local:
                kind_rank = 0 if n.kind == "LOCAL_NODE" else 1
            else:
                kind_rank = 0 if n.kind == "CLOUD_NODE" else 1
            lat = n.latency_ms if n.latency_ms is not None else 999_999.0
            return (health_rank, kind_rank, lat)

        chosen = min(eligible, key=rank_key)
        return {
            "selected": True,
            "node_id": chosen.node_id,
            "kind": chosen.kind,
            "endpoint": chosen.endpoint,
            "health_state": chosen.health_state,
            "latency_ms": chosen.latency_ms,
            "verified": False,
        }
