from omnia_dev_engine.integration.uaee_vault_policy import (
    VaultAccessRequest,
    evaluate_vault_policy,
)


def test_denies_general_and_autonomous_agents():
    req = VaultAccessRequest(
        actor_role="general",
        is_autonomous=True,
        path="ingestion/uaee_vault_isolated/item.bin",
        tier="QUARANTINED_SENSITIVE",
        action="link_hash_only",
        human_approval_id="APR-1",
        external_attestation_ok=True,
    )
    assert evaluate_vault_policy(req) == ("DENY", "AUTONOMOUS_OR_GENERAL_AGENT_FORBIDDEN")


def test_denies_read_and_execute_even_for_audit_officer():
    for action in ("read_content", "execute"):
        req = VaultAccessRequest(
            actor_role="audit_officer",
            is_autonomous=False,
            path="ingestion/uaee_vault_isolated/item.bin",
            tier="QUARANTINED_SENSITIVE",
            action=action,
            human_approval_id="APR-1",
            external_attestation_ok=True,
        )
        assert evaluate_vault_policy(req) == ("DENY", "VAULT_CONTENT_AND_EXECUTION_BLOCKED")


def test_allows_hash_link_only_with_approval_and_attestation():
    req = VaultAccessRequest(
        actor_role="audit_officer",
        is_autonomous=False,
        path="ingestion/uaee_vault_isolated/item.bin",
        tier="QUARANTINED_SENSITIVE",
        action="link_hash_only",
        human_approval_id="APR-1",
        external_attestation_ok=True,
    )
    assert evaluate_vault_policy(req) == ("ALLOW", "HASH_PROVENANCE_ONLY")
