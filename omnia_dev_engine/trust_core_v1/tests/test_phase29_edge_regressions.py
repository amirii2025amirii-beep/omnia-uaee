from __future__ import annotations

import unittest

from omnia_dev_engine.trust_core_v1.attestation_contract_v2 import (
    REQUIRED_GATE_IDS,
    validate_attestation_contract,
)
from omnia_dev_engine.trust_core_v1.contradiction_detector import ContradictionDetector
from omnia_dev_engine.trust_core_v1.claim_engine import ClaimEngine
from omnia_dev_engine.trust_core_v1.dependency_graph import SourceDependencyGraph
from omnia_dev_engine.trust_core_v1.evidence_graph import SQLiteEvidenceGraph
from omnia_dev_engine.trust_core_v1.evidence_registry import EvidenceRegistry
from omnia_dev_engine.trust_core_v1.external_attestation import evaluate_external_attestation
from omnia_dev_engine.trust_core_v1.long_horizon_integrity import LongHorizonGoalTracker
from omnia_dev_engine.trust_core_v1.temporal_validator import TemporalValidator
from omnia_dev_engine.trust_core_v1.universal_data_model import Dependency, Evidence


class Phase29EdgeAndRegressionTests(unittest.TestCase):
    def test_evidenced_independent_requires_evidence_refs(self) -> None:
        ts = "2026-12-10T10:00:00Z"
        graph = SourceDependencyGraph()
        with self.assertRaises(ValueError):
            graph.add_dependency(
                Dependency(
                    dependency_id="dep-indep-no-ev",
                    source_entity_id="src-1",
                    target_entity_id="src-2",
                    relation_type="INDEPENDENT_OF",
                    created_at=ts,
                    independence_state="EVIDENCED_INDEPENDENT",
                    evidence_refs=(),
                )
            )

        dep = graph.add_dependency(
            Dependency(
                dependency_id="dep-indep-with-ev",
                source_entity_id="src-1",
                target_entity_id="src-2",
                relation_type="INDEPENDENT_OF",
                created_at=ts,
                independence_state="EVIDENCED_INDEPENDENT",
                evidence_refs=("ev-audit-01",),
            )
        )
        self.assertEqual(dep.independence_state, "EVIDENCED_INDEPENDENT")
        self.assertEqual(dep.evidence_refs, ("ev-audit-01",))

    def test_uppercase_vs_lowercase_checkpoint_digest_behavior(self) -> None:
        upper_digest = "A" * 64
        lower_digest = "a" * 64
        record_v2 = {
            "record_id": "ATT-CASE-01",
            "schema_version": "2.0.0",
            "created_at_utc": "2026-12-10T10:05:00+00:00",
            "target_scope": "OMNIA_TRUST_CORE_V1_PHASES_0_28_LAYER_5",
            "reference_checkpoint_sha256": upper_digest,
            "attestor": {
                "authority_name": "",
                "authority_type": "INDEPENDENT_EXTERNAL_AUDITOR",
                "independent_external_authority": False,
                "signature_or_proof_ref": "",
            },
            "non_self_referential_guarantees": {
                "self_attested": False,
                "model_consensus_used": False,
                "legacy_mutated": False,
            },
            "gate_attestations": [
                {
                    "gate_id": gid,
                    "status": "PENDING_EXTERNAL_ATTESTATION",
                    "evidence_ref": "",
                }
                for gid in sorted(REQUIRED_GATE_IDS)
            ],
            "verified": False,
        }
        res_v2 = validate_attestation_contract(record_v2, lower_digest)
        self.assertTrue(res_v2["valid"])
        self.assertFalse(res_v2["verified"])

        raw_ext = {
            "record_id": "ATT-CASE-02",
            "schema_version": "1.0.0",
            "created_at_utc": "2026-12-10T10:05:00+00:00",
            "target_scope": "OMNIA_TRUST_CORE_V1_PHASES_0_28_LAYER_5",
            "reference_checkpoint_sha256": upper_digest,
            "attestor": {
                "authority_name": "Auditor",
                "authority_type": "INDEPENDENT_EXTERNAL_AUDITOR",
                "independent_external_authority": True,
                "signature_or_proof_ref": "sig://1",
            },
            "non_self_referential_guarantees": {
                "self_attested": False,
                "model_consensus_used": False,
                "legacy_mutated": False,
            },
            "gate_attestations": [],
        }
        res_ext = evaluate_external_attestation(raw_ext, expected_checkpoint_sha256=lower_digest)
        self.assertFalse(res_ext.accepted_structure)
        self.assertFalse(res_ext.verified)

    def test_temporal_boundary_and_inverted_interval_checks(self) -> None:
        ev_reg = EvidenceRegistry()
        ev_reg.register_evidence(
            Evidence(
                evidence_id="ev-exact-window",
                evidence_type="HASH",
                content_hash="1" * 64,
                source_id="src-1",
                claim_id="cl-1",
                observed_at="2026-12-10T00:00:00Z",
                collected_at="2026-12-10T00:05:00Z",
                valid_from="2026-12-10T00:00:00Z",
                valid_until="2026-12-10T23:59:59Z",
            )
        )
        ev_reg.register_evidence(
            Evidence(
                evidence_id="ev-inverted",
                evidence_type="HASH",
                content_hash="2" * 64,
                source_id="src-1",
                claim_id="cl-1",
                observed_at="2026-12-10T02:00:00Z",
                collected_at="2026-12-10T01:00:00Z",
                valid_from="2026-12-10T10:00:00Z",
                valid_until="2026-12-10T05:00:00Z",
            )
        )
        tv = TemporalValidator(ev_reg)
        ok_res = tv.evaluate_evidence("ev-exact-window", "2026-12-10T00:00:00Z")
        self.assertTrue(ok_res.is_valid)

        bad_res = tv.evaluate_evidence("ev-inverted", "2026-12-10T06:00:00Z")
        self.assertFalse(bad_res.is_valid)
        self.assertIn("COLLECTED_EARLIER_THAN_OBSERVED", bad_res.reasons)
        self.assertIn("INVALID_VALIDITY_INTERVAL_ORDER", bad_res.reasons)

    def test_multiple_conflicting_evidences_and_graph_edge_replace(self) -> None:
        ts = "2026-12-10T10:15:00Z"
        claims = ClaimEngine()
        ev_reg = EvidenceRegistry()
        ev_reg.register_evidence(Evidence("ev-1", "HASH", "a" * 64, "s-1", "cl-1", ts, ts))
        ev_reg.register_evidence(Evidence("ev-2", "HASH", "b" * 64, "s-2", "cl-1", ts, ts))
        ev_reg.register_evidence(Evidence("ev-3", "HASH", "c" * 64, "s-3", "cl-1", ts, ts))
        det = ContradictionDetector(claims, ev_reg)
        conflicts = det.scan_evidence_digest_conflicts(ts)
        self.assertEqual(len(conflicts), 1)

        graph = SQLiteEvidenceGraph(":memory:")
        try:
            graph.upsert_node("n1", "Source", "Node 1", ts)
            graph.upsert_node("n2", "Evidence", "Node 2", ts)
            graph.add_edge("e-same", "n1", "DERIVED_FROM", "n2", ts, metadata={"v": 1})
            graph.add_edge("e-same", "n1", "SUPPORTS", "n2", ts, metadata={"v": 2})
            edges = graph.outgoing_edges("n1")
            self.assertEqual(len(edges), 1)
            self.assertEqual(edges[0]["relation"], "SUPPORTS")
        finally:
            graph.close()

    def test_long_horizon_recovery_restores_aligned_state(self) -> None:
        ts = "2026-12-10T10:20:00Z"
        tracker = LongHorizonGoalTracker()
        tracker.register_goal("g-rec", "Run full verification", ts, ("s1", "s2"))
        tracker.advance("g-rec", "cp-1", ts, "s1")
        tracker.halt_or_drift("g-rec", "cp-halt", ts, "DRIFT_DETECTED")
        self.assertFalse(tracker.is_goal_complete("g-rec"))
        recovered = tracker.recover_from_last_aligned_checkpoint("g-rec", "cp-rec", ts)
        self.assertTrue(recovered.goal_aligned)
        self.assertIsNone(recovered.halted_reason)
        self.assertEqual(recovered.completed_steps, ("s1",))
        self.assertEqual(recovered.pending_steps, ("s2",))


if __name__ == "__main__":
    unittest.main(verbosity=2)
