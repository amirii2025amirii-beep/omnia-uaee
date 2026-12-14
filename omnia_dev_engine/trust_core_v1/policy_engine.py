from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from omnia_dev_engine.trust_core_v1.universal_data_model import _require_non_empty, _require_timestamp

ALLOWED_POLICY_VERDICTS: tuple[str, ...] = ("ALLOW", "DENY", "REVIEW")
ALLOWED_RISK_LEVELS: tuple[str, ...] = ("LOW", "MEDIUM", "HIGH", "CRITICAL")


@dataclass(frozen=True)
class PolicyRule:
    rule_id: str
    action_type: str
    risk_level: str
    verdict: str
    allowed_scopes: tuple[str, ...] = ()
    requires_human_approval: bool = False
    description: str = ""

    def __post_init__(self) -> None:
        _require_non_empty(self.rule_id, "rule_id")
        _require_non_empty(self.action_type, "action_type")
        if self.risk_level not in ALLOWED_RISK_LEVELS:
            raise ValueError(f"Invalid risk_level: {self.risk_level}")
        if self.verdict not in ALLOWED_POLICY_VERDICTS:
            raise ValueError(f"Invalid policy verdict: {self.verdict}")
        if self.verdict == "ALLOW" and self.requires_human_approval:
            raise ValueError("ALLOW rule cannot set requires_human_approval=True; use REVIEW")


@dataclass(frozen=True)
class PolicyDecisionRecord:
    decision_id: str
    subject_id: str
    action_type: str
    risk_level: str
    verdict: str
    matched_rule_id: str
    evaluated_at: str
    reason: str


@dataclass
class PolicyEngine:
    """Default-deny policy evaluator for agent actions, scopes, and risk tiers."""

    _rules: dict[str, PolicyRule] = field(default_factory=dict)
    _decisions: list[PolicyDecisionRecord] = field(default_factory=list)

    def add_rule(self, rule: PolicyRule) -> PolicyRule:
        if rule.rule_id in self._rules:
            raise ValueError(f"Duplicate rule_id: {rule.rule_id}")
        self._rules[rule.rule_id] = rule
        return rule

    def evaluate(
        self,
        decision_id: str,
        subject_id: str,
        action_type: str,
        scope: str,
        risk_level: str,
        evaluated_at: str,
    ) -> PolicyDecisionRecord:
        _require_non_empty(decision_id, "decision_id")
        _require_non_empty(subject_id, "subject_id")
        _require_non_empty(action_type, "action_type")
        _require_non_empty(scope, "scope")
        _require_timestamp(evaluated_at, "evaluated_at")
        if risk_level not in ALLOWED_RISK_LEVELS:
            raise ValueError(f"Invalid risk_level: {risk_level}")

        matching = [
            r
            for r in self._rules.values()
            if r.action_type == action_type.strip()
            and r.risk_level == risk_level
            and (not r.allowed_scopes or scope.strip() in r.allowed_scopes)
        ]

        if not matching:
            rec = PolicyDecisionRecord(
                decision_id=decision_id.strip(),
                subject_id=subject_id.strip(),
                action_type=action_type.strip(),
                risk_level=risk_level,
                verdict="DENY",
                matched_rule_id="DEFAULT_DENY",
                evaluated_at=evaluated_at,
                reason="NO_MATCHING_POLICY_DEFAULT_DENY",
            )
            self._decisions.append(rec)
            return rec

        # Most restrictive verdict among matching rules wins: DENY > REVIEW > ALLOW.
        precedence = {"DENY": 3, "REVIEW": 2, "ALLOW": 1}
        selected = max(matching, key=lambda r: precedence[r.verdict])
        rec = PolicyDecisionRecord(
            decision_id=decision_id.strip(),
            subject_id=subject_id.strip(),
            action_type=action_type.strip(),
            risk_level=risk_level,
            verdict=selected.verdict,
            matched_rule_id=selected.rule_id,
            evaluated_at=evaluated_at,
            reason=selected.description or f"MATCHED_RULE_{selected.rule_id}",
        )
        self._decisions.append(rec)
        return rec

    def evaluate_with_attestation(
        self,
        *,
        decision_id: str,
        subject_id: str,
        action_type: str,
        scope: str,
        risk_level: str,
        evaluated_at: str,
        gate_verdict: dict[str, Any] | None = None,
        require_external_attestation: bool = True,
    ) -> PolicyDecisionRecord:
        _require_non_empty(decision_id, "decision_id")
        _require_non_empty(subject_id, "subject_id")
        _require_non_empty(action_type, "action_type")
        _require_non_empty(scope, "scope")
        _require_timestamp(evaluated_at, "evaluated_at")
        if risk_level not in ALLOWED_RISK_LEVELS:
            raise ValueError(f"Invalid risk_level: {risk_level}")

        if require_external_attestation:
            if not isinstance(gate_verdict, dict) or not bool(gate_verdict.get("accepted")):
                deny_code = str(
                    (gate_verdict or {}).get("deny_reason") or "MISSING_GATE_VERDICT"
                )
                rec = PolicyDecisionRecord(
                    decision_id=decision_id.strip(),
                    subject_id=subject_id.strip(),
                    action_type=action_type.strip(),
                    risk_level=risk_level,
                    verdict="DENY",
                    matched_rule_id="ATTESTATION_GATE_DENY",
                    evaluated_at=evaluated_at,
                    reason=f"ATTESTATION_REJECTED:{deny_code}",
                )
                self._decisions.append(rec)
                return rec

            if not str(gate_verdict.get("gate_sha256") or "").strip() or not str(
                gate_verdict.get("attestation_sha256") or ""
            ).strip():
                rec = PolicyDecisionRecord(
                    decision_id=decision_id.strip(),
                    subject_id=subject_id.strip(),
                    action_type=action_type.strip(),
                    risk_level=risk_level,
                    verdict="DENY",
                    matched_rule_id="ATTESTATION_DIGEST_MISSING",
                    evaluated_at=evaluated_at,
                    reason="MISSING_GATE_OR_ATTESTATION_SHA256",
                )
                self._decisions.append(rec)
                return rec

        return self.evaluate(
            decision_id=decision_id,
            subject_id=subject_id,
            action_type=action_type,
            scope=scope,
            risk_level=risk_level,
            evaluated_at=evaluated_at,
        )

    def decisions(self) -> tuple[PolicyDecisionRecord, ...]:
        return tuple(self._decisions)
