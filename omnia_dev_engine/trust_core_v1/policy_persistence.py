from __future__ import annotations

import json
from pathlib import Path

from omnia_dev_engine.trust_core_v1.policy_engine import PolicyEngine, PolicyRule


class PolicyFileStore:
    """Persists policy rules as JSON; validation happens in PolicyRule on load."""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)

    @property
    def path(self) -> Path:
        return self._path

    def exists(self) -> bool:
        return self._path.exists()

    def save(self, policy_engine: PolicyEngine) -> None:
        rules = sorted(policy_engine._rules.values(), key=lambda r: r.rule_id)
        payload = {
            "version": 1,
            "rules": [
                {
                    "rule_id": r.rule_id,
                    "action_type": r.action_type,
                    "risk_level": r.risk_level,
                    "verdict": r.verdict,
                    "allowed_scopes": list(r.allowed_scopes),
                    "requires_human_approval": r.requires_human_approval,
                    "description": r.description,
                }
                for r in rules
            ],
        }
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(self._path.suffix + ".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(self._path)

    def load(self, policy_engine: PolicyEngine) -> int:
        raw = self._path.read_text(encoding="utf-8")
        if not raw.strip():
            return 0
        data = json.loads(raw)
        if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("rules"), list):
            raise ValueError("INVALID_POLICY_FILE_STRUCTURE")
        loaded = 0
        for item in data["rules"]:
            rule = PolicyRule(
                rule_id=str(item["rule_id"]),
                action_type=str(item["action_type"]),
                risk_level=str(item["risk_level"]),
                verdict=str(item["verdict"]),
                allowed_scopes=tuple(str(s) for s in item.get("allowed_scopes", [])),
                requires_human_approval=bool(item.get("requires_human_approval", False)),
                description=str(item.get("description", "")),
            )
            policy_engine.add_rule(rule)
            loaded += 1
        return loaded
