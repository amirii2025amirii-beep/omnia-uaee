from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Decision = Literal["ALLOW", "DENY"]


@dataclass(frozen=True)
class VaultAccessRequest:
    actor_role: str
    is_autonomous: bool
    path: str
    tier: str
    action: Literal["read_content", "execute", "link_hash_only"]
    human_approval_id: str | None = None
    external_attestation_ok: bool = False


def evaluate_vault_policy(req: VaultAccessRequest) -> tuple[Decision, str]:
    normalized = req.path.replace("\\", "/").lstrip("./")
    is_quarantined = (
        req.tier == "QUARANTINED_SENSITIVE"
        or normalized.startswith("ingestion/uaee_vault_isolated/")
    )
    if not is_quarantined:
        return "DENY", "OUT_OF_VAULT_SCOPE"
    if req.is_autonomous or req.actor_role == "general":
        return "DENY", "AUTONOMOUS_OR_GENERAL_AGENT_FORBIDDEN"
    if req.action in ("read_content", "execute"):
        return "DENY", "VAULT_CONTENT_AND_EXECUTION_BLOCKED"
    if req.action == "link_hash_only":
        if (
            req.actor_role == "audit_officer"
            and req.human_approval_id
            and req.external_attestation_ok
        ):
            return "ALLOW", "HASH_PROVENANCE_ONLY"
        return "DENY", "MISSING_HUMAN_APPROVAL_OR_ATTESTATION"
    return "DENY", "DEFAULT_DENY"
