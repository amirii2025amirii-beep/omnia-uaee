from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from omnia_dev_engine.trust_core_v1.policy_engine import PolicyEngine
from omnia_dev_engine.trust_core_v1.universal_data_model import (
    Authorization,
    _require_non_empty,
    _require_timestamp,
)


@dataclass
class AuthorizationGate:
    """Enforces policy evaluation and human approval before consequential execution."""

    policy_engine: PolicyEngine
    _authorizations: dict[str, Authorization] = field(default_factory=dict)

    def request_authorization(
        self,
        authorization_id: str,
        action_id: str,
        subject_id: str,
        action_type: str,
        scope: str,
        risk_level: str,
        requested_at: str,
    ) -> Authorization:
        _require_non_empty(authorization_id, "authorization_id")
        _require_non_empty(action_id, "action_id")
        _require_timestamp(requested_at, "requested_at")

        pol = self.policy_engine.evaluate(
            decision_id=f"pol-{authorization_id}",
            subject_id=subject_id,
            action_type=action_type,
            scope=scope,
            risk_level=risk_level,
            evaluated_at=requested_at,
        )

        if pol.verdict == "ALLOW":
            decision = "AUTHORIZED"
        elif pol.verdict == "REVIEW":
            decision = "PENDING_APPROVAL"
        else:
            decision = "DENIED"

        auth = Authorization(
            authorization_id=authorization_id.strip(),
            action_id=action_id.strip(),
            subject_id=subject_id.strip(),
            decided_at=requested_at,
            decision=decision,
            policy_ref=pol.matched_rule_id,
            approver_id=None,
            reason=pol.reason,
        )
        self._authorizations[auth.authorization_id] = auth
        return auth

    def approve_pending(
        self,
        authorization_id: str,
        approver_id: str,
        approved_at: str,
        note: str = "HUMAN_APPROVED",
    ) -> Authorization:
        _require_non_empty(approver_id, "approver_id")
        _require_timestamp(approved_at, "approved_at")
        current = self.get_authorization(authorization_id)
        if current.decision != "PENDING_APPROVAL":
            raise ValueError(f"Only PENDING_APPROVAL authorizations can be approved; got {current.decision}")
        approved = Authorization(
            authorization_id=current.authorization_id,
            action_id=current.action_id,
            subject_id=current.subject_id,
            decided_at=approved_at,
            decision="AUTHORIZED",
            policy_ref=current.policy_ref,
            approver_id=approver_id.strip(),
            reason=note,
        )
        self._authorizations[authorization_id] = approved
        return approved

    def request_with_attestation(
        self,
        *,
        authorization_id: str,
        action_id: str,
        subject_id: str,
        action_type: str,
        scope: str,
        risk_level: str,
        requested_at: str,
        gate_verdict: dict[str, Any] | None = None,
        require_external_attestation: bool = True,
    ) -> Authorization:
        _require_non_empty(authorization_id, "authorization_id")
        _require_non_empty(action_id, "action_id")
        _require_timestamp(requested_at, "requested_at")

        pol = self.policy_engine.evaluate_with_attestation(
            decision_id=f"pol-{authorization_id}",
            subject_id=subject_id,
            action_type=action_type,
            scope=scope,
            risk_level=risk_level,
            evaluated_at=requested_at,
            gate_verdict=gate_verdict,
            require_external_attestation=require_external_attestation,
        )

        if pol.verdict == "ALLOW":
            decision = "AUTHORIZED"
        elif pol.verdict == "REVIEW":
            decision = "PENDING_APPROVAL"
        else:
            decision = "DENIED"

        auth = Authorization(
            authorization_id=authorization_id.strip(),
            action_id=action_id.strip(),
            subject_id=subject_id.strip(),
            decided_at=requested_at,
            decision=decision,
            policy_ref=pol.matched_rule_id,
            approver_id=None,
            reason=pol.reason,
        )
        self._authorizations[auth.authorization_id] = auth
        return auth

    def can_execute(self, authorization_id: str) -> bool:
        return self.get_authorization(authorization_id).decision == "AUTHORIZED"

    def get_authorization(self, authorization_id: str) -> Authorization:
        if authorization_id not in self._authorizations:
            raise KeyError(f"Unknown authorization_id: {authorization_id}")
        return self._authorizations[authorization_id]
