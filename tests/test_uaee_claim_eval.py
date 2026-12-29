from pathlib import Path

from omnia_dev_engine.integration.uaee_claim_eval import evaluate_uaee_claim_readiness


def test_claim_readiness_uses_real_claim_engine_and_evaluator():
    repo_root = Path(__file__).resolve().parents[1]
    _, _, snap = evaluate_uaee_claim_readiness(repo_root, limit=5)

    assert snap.evidence_count == 5
    assert snap.verified_count == 0
    assert snap.unverified_count == 5
    assert snap.claim_status != "VERIFIED"
    assert snap.gate_default_decision == "DENIED"
    assert snap.gate_can_execute is False
