#!/usr/bin/env bash
# 044 (self-contained): Phase 101 first REAL epistemic producer.
# Wires the per-claim epistemic_status of design 041 into the one real
# receipt producer: omnia_dev_engine/trust_core_v1/integration_coordinator.py
# (record_end_to_end_step). Conservative fail-closed mapping: the claim is
# graded OBSERVED ONLY if its trust-chain status is OBSERVED/SUPPORTED/VERIFIED
# AND the evidence recorded in THIS receipt is linked to the claim; every
# other status stays UNKNOWN (explicit field). No automatic upgrade path.
# Plus NEW test file tests/test_phase101_first_producer.py (4 tests).
# Second modification of an existing module this phase - additive only,
# digest/signature behavior unchanged. TWO gated artifacts, both fail-closed
# and idempotent; partial-state guard like 042; both .new files written AND
# gated before any mv. Constants embedded (94N-fix).
M="omnia_dev_engine/trust_core_v1/integration_coordinator.py"
T="tests/test_phase101_first_producer.py"
M_OLD="484c5203a15201ffe4a19118b1053fc093d410d5808dc427ee4555f58ca79001"
M_NEW="7e651aecd4ef5149d8ab544954d0c22548c6e1fba6e29ff21bff8e82171a3fa8"
T_SHA="de106dac42d77db082fb42ab1c4126e91f7e51dccc073da611a03588ce07fb78"
if [ -f "$M" ] && [ -f "$T" ] && echo "$M_NEW  $M" | sha256sum -c - >/dev/null 2>&1; then echo "044_ALREADY_PRESENT"; exit 0; fi
M_IS_NEW=0
if [ -f "$M" ] && echo "$M_NEW  $M" | sha256sum -c - >/dev/null 2>&1; then M_IS_NEW=1; fi
if [ "$M_IS_NEW" = "1" ] || [ -f "$T" ]; then echo "044_PARTIAL_STATE_FAIL_STOP"; exit 1; fi
if [ ! -f "$M" ]; then echo "044_MODULE_MISSING_FAIL_STOP"; exit 1; fi
echo "$M_OLD  $M" | sha256sum -c - >/dev/null 2>&1 || { echo "044_MOD_PRE_GATE_FAIL_STOP"; exit 1; }
cat > "$M.new" <<'P44MOD'
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from omnia_dev_engine.trust_core_v1.action_registry import ActionRegistry
from omnia_dev_engine.trust_core_v1.agent_identity import AgentIdentityRegistry
from omnia_dev_engine.trust_core_v1.authorization_gate import AuthorizationGate
from omnia_dev_engine.trust_core_v1.claim_engine import ClaimEngine
from omnia_dev_engine.trust_core_v1.contradiction_detector import ContradictionDetector
from omnia_dev_engine.trust_core_v1.dependency_graph import SourceDependencyGraph
from omnia_dev_engine.trust_core_v1.evidence_graph import SQLiteEvidenceGraph
from omnia_dev_engine.trust_core_v1.evidence_registry import EvidenceRegistry
from omnia_dev_engine.trust_core_v1.independent_validator import IndependentValidator
from omnia_dev_engine.trust_core_v1.long_horizon_integrity import LongHorizonGoalTracker
from omnia_dev_engine.trust_core_v1.observability import TrustCoreObservabilityReport
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyEngine
from omnia_dev_engine.trust_core_v1.provenance_engine import ProvenanceEngine, ProvenanceHop
from omnia_dev_engine.trust_core_v1.receipt_generator import EvidenceReceiptGenerator
from omnia_dev_engine.trust_core_v1.source_registry import SourceRegistry
from omnia_dev_engine.trust_core_v1.task_registry import TaskRegistry
from omnia_dev_engine.trust_core_v1.temporal_validator import TemporalValidator
from omnia_dev_engine.trust_core_v1.universal_data_model import (
    Action,
    Agent,
    Claim,
    Evidence,
    Source,
    Task,
)


@dataclass
class TrustCoreV1Coordinator:
    """Wires Trust Core v1 registries, validators, policy gate, graph, and receipt generator."""

    agents: AgentIdentityRegistry = field(default_factory=AgentIdentityRegistry)
    tasks: TaskRegistry = field(default_factory=TaskRegistry)
    actions: ActionRegistry = field(default_factory=ActionRegistry)
    sources: SourceRegistry = field(default_factory=SourceRegistry)
    claims: ClaimEngine = field(default_factory=ClaimEngine)
    evidence: EvidenceRegistry = field(default_factory=EvidenceRegistry)
    provenance: ProvenanceEngine = field(default_factory=ProvenanceEngine)
    dependencies: SourceDependencyGraph = field(default_factory=SourceDependencyGraph)
    policy_engine: PolicyEngine = field(default_factory=PolicyEngine)
    receipts: EvidenceReceiptGenerator = field(default_factory=EvidenceReceiptGenerator)
    goals: LongHorizonGoalTracker = field(default_factory=LongHorizonGoalTracker)
    graph_db_path: str = ":memory:"

    def __post_init__(self) -> None:
        self.graph = SQLiteEvidenceGraph(self.graph_db_path)
        self.temporal_validator = TemporalValidator(self.evidence)
        self.contradictions = ContradictionDetector(self.claims, self.evidence)
        self.auth_gate = AuthorizationGate(self.policy_engine)
        self.independent_validator = IndependentValidator(
            verifier_id="INDEPENDENT_VALIDATOR_CORE_01",
            claim_engine=self.claims,
            evidence_registry=self.evidence,
            source_registry=self.sources,
            dependency_graph=self.dependencies,
        )
        self.observability = TrustCoreObservabilityReport(
            agents=self.agents,
            tasks=self.tasks,
            actions=self.actions,
            sources=self.sources,
            claims=self.claims,
            evidence=self.evidence,
            provenance=self.provenance,
            contradictions=self.contradictions,
            receipts=self.receipts,
            goals=self.goals,
        )

    def record_end_to_end_step(
        self,
        agent: Agent,
        task: Task,
        action: Action,
        source: Source,
        claim: Claim,
        ev: Evidence,
        chain_id: str,
        scope: str,
        risk_level: str,
        receipt_id: str,
        recorded_at: str,
        external_gate_verdict: dict[str, Any] | None = None,
        require_external_attestation: bool = False,
    ) -> dict[str, Any]:
        if agent.agent_id not in self.agents._agents:
            self.agents.register_agent(agent)
        if task.task_id not in self.tasks._tasks:
            self.tasks.create_task(task)
        if action.action_id not in self.actions._actions:
            self.actions.register_action(action)
        if source.source_id not in self.sources._sources:
            self.sources.register_source(source)
        if claim.claim_id not in self.claims._claims:
            self.claims.register_claim(claim)
        if ev.evidence_id not in self.evidence._evidence:
            self.evidence.register_evidence(ev)

        h_src = ProvenanceHop(f"{chain_id}-h1", chain_id, "SOURCE", source.source_id, recorded_at, "0" * 64, source.content_hash)
        h_clm = ProvenanceHop(
            f"{chain_id}-h2",
            chain_id,
            "CLAIM",
            claim.claim_id,
            recorded_at,
            source.content_hash,
            ev.content_hash,
            parent_hop_id=h_src.hop_id,
        )
        self.provenance.append_hop(h_src)
        self.provenance.append_hop(h_clm)

        self.graph.upsert_node(source.source_id, "Source", source.locator, recorded_at, epistemic_state=source.status)
        self.graph.upsert_node(claim.claim_id, "Claim", claim.claim_text, recorded_at, epistemic_state=claim.status)
        self.graph.upsert_node(ev.evidence_id, "Evidence", ev.evidence_type, recorded_at, epistemic_state=ev.verification_status)
        self.graph.add_edge(f"edge-{source.source_id}-{ev.evidence_id}", source.source_id, "DERIVED_FROM", ev.evidence_id, recorded_at)
        self.graph.add_edge(f"edge-{ev.evidence_id}-{claim.claim_id}", ev.evidence_id, "SUPPORTS", claim.claim_id, recorded_at)

        if require_external_attestation:
            auth = self.auth_gate.request_with_attestation(
                authorization_id=f"auth-{action.action_id}",
                action_id=action.action_id,
                subject_id=agent.agent_id,
                action_type=action.action_type,
                scope=scope,
                risk_level=risk_level,
                requested_at=recorded_at,
                gate_verdict=external_gate_verdict,
                require_external_attestation=True,
            )
        else:
            auth = self.auth_gate.request_authorization(
                authorization_id=f"auth-{action.action_id}",
                action_id=action.action_id,
                subject_id=agent.agent_id,
                action_type=action.action_type,
                scope=scope,
                risk_level=risk_level,
                requested_at=recorded_at,
            )
        ver = self.independent_validator.validate_claim(
            verification_id=f"ver-{claim.claim_id}",
            claim_id=claim.claim_id,
            evaluated_at=recorded_at,
            requested_by="INDEPENDENT_AUDIT_RUNNER",
        )
        temp = self.temporal_validator.evaluate_evidence(ev.evidence_id, recorded_at)

        # Phase 101: first real epistemic producer - the producer STATES the
        # per-claim epistemic_status and the receipt schema constrains it
        # (design docs/OMNIA_PROOF_CARRYING_RECEIPTS_DESIGN_20261228.md
        # sections 3-4). Conservative fail-closed mapping: a claim is graded
        # OBSERVED on the receipt ONLY if its trust-chain status is positively
        # evaluated (OBSERVED / SUPPORTED / VERIFIED) AND the evidence recorded
        # in THIS receipt is linked to the claim; every other status stays
        # UNKNOWN. No automatic upgrade path; correction = new receipt.
        epistemic_status = "UNKNOWN"
        if (
            claim.status in ("OBSERVED", "SUPPORTED", "VERIFIED")
            and ev.evidence_id in claim.evidence_ids
        ):
            epistemic_status = "OBSERVED"
        receipt_claims = [
            {
                "claim_id": claim.claim_id,
                "status": claim.status,
                "epistemic_status": epistemic_status,
            }
        ]
        if epistemic_status == "OBSERVED":
            receipt_claims[0]["evidence_ids"] = [ev.evidence_id]

        receipt = self.receipts.build_receipt(
            receipt_id=receipt_id,
            task_id=task.task_id,
            agent={"agent_id": agent.agent_id, "provider": agent.provider, "model": agent.model},
            created_at=recorded_at,
            claims=receipt_claims,
            sources=[{"source_id": source.source_id, "digest": source.content_hash}],
            evidence=[{"evidence_id": ev.evidence_id, "temporal_valid": temp.is_valid}],
            actions=[{"action_id": action.action_id, "status": action.execution_status}],
            validation_status=ver.status,
            independently_verified=False,
            authorization_status=auth.decision,
            execution_status=action.execution_status,
            final_state="UNKNOWN",
        )
        return {
            "authorization": auth.decision,
            "validation_status": ver.status,
            "verified": False,
            "receipt_id": receipt["receipt_id"],
            "receipt_hash": receipt["audit"]["content_hash"],
        }

    def close(self) -> None:
        self.graph.close()
P44MOD
echo "$M_NEW  $M.new" | sha256sum -c - >/dev/null 2>&1 || { echo "044_MOD_CHECKSUM_FAIL_NO_MV"; rm -f "$M.new"; exit 1; }
cat > "$T.new" <<'P44TST'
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
P44TST
echo "$T_SHA  $T.new" | sha256sum -c - >/dev/null 2>&1 || { echo "044_TEST_CHECKSUM_FAIL_NO_MV"; rm -f "$M.new"; rm -f "$T.new"; exit 1; }
mv "$M.new" "$M"
mv "$T.new" "$T"
echo "044_MODULE_OK"
echo "044_TESTS_OK"
echo "044_APPLIED"
