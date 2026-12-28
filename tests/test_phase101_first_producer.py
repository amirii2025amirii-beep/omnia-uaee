from __future__ import annotations

import unittest

from omnia_dev_engine.trust_core_v1.integration_coordinator import (
    TrustCoreV1Coordinator,
)
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.universal_data_model import (
    Action,
    Agent,
    Claim,
    Evidence,
    Source,
    Task,
)

TS = "2026-12-28T22:30:00Z"
EV_SHA = "b" * 64


def _coord() -> TrustCoreV1Coordinator:
    coord = TrustCoreV1Coordinator()
    coord.policy_engine.add_rule(
        PolicyRule(
            rule_id="R-P101-ALLOW",
            action_type="inspect",
            risk_level="LOW",
            verdict="ALLOW",
            allowed_scopes=("mission:inspect",),
        )
    )
    return coord


def _agent() -> Agent:
    return Agent(
        agent_id="ag-101",
        agent_name="Producer",
        provider="local",
        model="test-model",
        model_version="1.0",
        created_at=TS,
    )


def _claim(claim_id: str, status: str, linked: bool) -> Claim:
    return Claim(
        claim_id=claim_id,
        claim_text="Phase 101 first producer claim",
        task_id="task-101",
        agent_id="ag-101",
        created_at=TS,
        source_ids=("src-101",),
        evidence_ids=("ev-101",) if linked else (),
        status=status,
    )


def _run(coord: TrustCoreV1Coordinator, claim: Claim, receipt_id: str) -> dict:
    task = Task(task_id="task-101", objective="P101", created_at=TS)
    source = Source(
        source_id="src-101",
        source_type="MEMPOOL",
        locator="mempool://tx/101",
        acquired_at=TS,
        content_hash="c" * 64,
        status="OBSERVED",
    )
    ev = Evidence(
        evidence_id="ev-101",
        evidence_type="TX_PROOF",
        content_hash=EV_SHA,
        source_id="src-101",
        claim_id=claim.claim_id,
        observed_at=TS,
        collected_at=TS,
        verification_status="UNVERIFIED",
    )
    act = Action(
        action_id="act-101-" + receipt_id,
        task_id="task-101",
        agent_id="ag-101",
        action_type="inspect",
        created_at=TS,
    )
    out = coord.record_end_to_end_step(
        agent=_agent(),
        task=task,
        action=act,
        source=source,
        claim=claim,
        ev=ev,
        chain_id="chain-" + receipt_id,
        scope="mission:inspect",
        risk_level="LOW",
        receipt_id=receipt_id,
        recorded_at=TS,
    )
    return coord.receipts.get_receipt(receipt_id)


class Phase101FirstProducerTests(unittest.TestCase):
    """Phase 101 - first real epistemic producer in the coordinator."""

    def test_supported_linked_claim_is_observed(self) -> None:
        coord = _coord()
        rec = _run(coord, _claim("clm-s", "SUPPORTED", True), "rcp-101-1")
        self.assertEqual(rec["claims"][0]["epistemic_status"], "OBSERVED")
        self.assertEqual(rec["claims"][0]["evidence_ids"], ["ev-101"])
        self.assertTrue(coord.receipts.verify_reproducibility("rcp-101-1"))

    def test_unknown_claim_stays_unknown(self) -> None:
        coord = _coord()
        rec = _run(coord, _claim("clm-u", "UNKNOWN", True), "rcp-101-2")
        self.assertEqual(rec["claims"][0]["epistemic_status"], "UNKNOWN")
        self.assertNotIn("evidence_ids", rec["claims"][0])
        self.assertTrue(coord.receipts.verify_reproducibility("rcp-101-2"))

    def test_contradicted_claim_is_not_upgraded(self) -> None:
        coord = _coord()
        rec = _run(coord, _claim("clm-c", "CONTRADICTED", True), "rcp-101-3")
        self.assertEqual(rec["claims"][0]["epistemic_status"], "UNKNOWN")
        self.assertNotIn("evidence_ids", rec["claims"][0])

    def test_unlinked_evidence_stays_unknown(self) -> None:
        coord = _coord()
        rec = _run(coord, _claim("clm-l", "SUPPORTED", False), "rcp-101-4")
        self.assertEqual(rec["claims"][0]["epistemic_status"], "UNKNOWN")
        self.assertNotIn("evidence_ids", rec["claims"][0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
