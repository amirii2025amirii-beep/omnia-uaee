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
