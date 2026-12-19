"""Phase 66: deterministic temporal freshness validation over the
governed evidence graph (P1).

Read-only validator: flags CLAIM/EVIDENCE/SOURCE nodes whose
created_at is older than the policy window. Produces no receipts and
mutates nothing; unparseable timestamps are listed, never guessed
(fail-closed).
"""

from __future__ import annotations

from datetime import datetime, timezone

FRESH = "FRESH"
STALE = "STALE"
UNPARSEABLE = "UNPARSEABLE"
UNKNOWN = "UNKNOWN"
CHECKED_KINDS = ("CLAIM", "EVIDENCE", "SOURCE")


def parse_timestamp(value) -> datetime | None:
    try:
        text = str(value).strip().replace("Z", "+00:00")
        parsed = datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _field(obj, name, default=None):
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


class FreshnessPolicy:
    def __init__(self, max_age_seconds: int, clock=None) -> None:
        if int(max_age_seconds) <= 0:
            raise ValueError("MAX_AGE_POSITIVE_REQUIRED")
        self.max_age_seconds = int(max_age_seconds)
        self._clock = clock

    def now(self) -> datetime:
        if self._clock is not None:
            value = self._clock()
            if value.tzinfo is None:
                value = value.replace(tzinfo=timezone.utc)
            return value
        return datetime.now(timezone.utc)


class EvidenceFreshnessValidator:
    def __init__(self, graph, policy: FreshnessPolicy) -> None:
        self._graph = graph
        self._policy = policy

    def _age_of(self, node, now) -> tuple[str, float]:
        ts = parse_timestamp(_created_at_of(node))
        if ts is None:
            return UNPARSEABLE, -1.0
        age = (now - ts).total_seconds()
        if age > self._policy.max_age_seconds:
            return STALE, age
        return FRESH, age

    def report(self) -> dict:
        now = self._policy.now()
        checked = 0
        stale = []
        unparseable = []
        for kind in CHECKED_KINDS:
            for node in self._graph.nodes(kind):
                checked += 1
                status, age = self._age_of(node, now)
                node_id = _node_id_of(node)
                if status == UNPARSEABLE:
                    unparseable.append({"node_id": node_id, "kind": kind})
                elif status == STALE:
                    stale.append({"node_id": node_id, "kind": kind,
                                  "age_seconds": age})
        return {
            "checked": checked,
            "stale_count": len(stale),
            "stale": stale,
            "unparseable": unparseable,
            "chain_valid": self._graph.verify_chain(),
            "policy_max_age_seconds": self._policy.max_age_seconds,
        }

    def is_fresh(self, node_id: str) -> str:
        now = self._policy.now()
        for kind in CHECKED_KINDS:
            for node in self._graph.nodes(kind):
                if _node_id_of(node) == str(node_id):
                    status, _ = self._age_of(node, now)
                    return status
        return UNKNOWN


def _node_payload(node):
    if isinstance(node, dict) and isinstance(node.get("node"), dict):
        return node["node"]
    return node


def _node_id_of(node) -> str:
    node = _node_payload(node)
    for nm in ("node_id", "id", "key", "uid"):
        v = _field(node, nm, None)
        if v:
            return str(v)
    return ""


def _created_at_of(node) -> str:
    node = _node_payload(node)
    for nm in ("created_at", "timestamp", "ts", "recorded_at", "created"):
        v = _field(node, nm, None)
        if v is None or v == "":
            continue
        if hasattr(v, "isoformat"):
            return str(v.isoformat())
        return str(v)
    return ""
