from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from omnia_dev_engine.trust_core_v1.action_registry import ActionRegistry
from omnia_dev_engine.trust_core_v1.agent_identity import AgentIdentityRegistry
from omnia_dev_engine.trust_core_v1.claim_engine import ClaimEngine
from omnia_dev_engine.trust_core_v1.contradiction_detector import ContradictionDetector
from omnia_dev_engine.trust_core_v1.evidence_registry import EvidenceRegistry
from omnia_dev_engine.trust_core_v1.long_horizon_integrity import LongHorizonGoalTracker
from omnia_dev_engine.trust_core_v1.provenance_engine import ProvenanceEngine
from omnia_dev_engine.trust_core_v1.receipt_generator import EvidenceReceiptGenerator
from omnia_dev_engine.trust_core_v1.source_registry import SourceRegistry
from omnia_dev_engine.trust_core_v1.task_registry import TaskRegistry


@dataclass
class TrustCoreObservabilityReport:
    """Reads actual recorded state across Trust Core v1 registries without synthetic metrics."""

    agents: AgentIdentityRegistry
    tasks: TaskRegistry
    actions: ActionRegistry
    sources: SourceRegistry
    claims: ClaimEngine
    evidence: EvidenceRegistry
    provenance: ProvenanceEngine
    contradictions: ContradictionDetector
    receipts: EvidenceReceiptGenerator
    goals: LongHorizonGoalTracker

    def build_snapshot(self) -> dict[str, Any]:
        unknown_claims = [c.claim_id for c in self.claims._claims.values() if c.status == "UNKNOWN"]
        return {
            "counts": {
                "agents": len(self.agents._agents),
                "tasks": len(self.tasks._tasks),
                "actions": len(self.actions._actions),
                "sources": len(self.sources._sources),
                "claims": len(self.claims._claims),
                "unknown_claims": len(unknown_claims),
                "evidence": len(self.evidence._evidence),
                "provenance_chains": len(self.provenance._chains),
                "conflicts": len(self.contradictions._conflicts),
                "receipts": len(self.receipts._receipts),
                "goals": len(self.goals._goals),
            },
            "unknown_claim_ids": sorted(unknown_claims),
            "verified": False,
            "implementation_complete": False,
        }

    def render_text_report(self) -> str:
        snap = self.build_snapshot()
        c = snap["counts"]
        lines = [
            "OMNIA TRUST CORE V1 — OBSERVABILITY SNAPSHOT",
            f"Agents: {c['agents']} | Tasks: {c['tasks']} | Actions: {c['actions']} | Sources: {c['sources']}",
            f"Claims: {c['claims']} (UNKNOWN: {c['unknown_claims']}) | Evidence: {c['evidence']}",
            f"Provenance Chains: {c['provenance_chains']} | Conflicts: {c['conflicts']} | Receipts: {c['receipts']} | Goals: {c['goals']}",
            "Verified Status: False (Awaiting independent attestation)",
        ]
        return "\n".join(lines)
