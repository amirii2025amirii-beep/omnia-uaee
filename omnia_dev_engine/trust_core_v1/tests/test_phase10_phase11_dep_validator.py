from __future__ import annotations

import unittest

from omnia_dev_engine.trust_core_v1.claim_engine import ClaimEngine
from omnia_dev_engine.trust_core_v1.dependency_graph import SourceDependencyGraph
from omnia_dev_engine.trust_core_v1.evidence_registry import EvidenceRegistry
from omnia_dev_engine.trust_core_v1.independent_validator import IndependentValidator
from omnia_dev_engine.trust_core_v1.source_registry import SourceRegistry
from omnia_dev_engine.trust_core_v1.universal_data_model import Claim, Evidence, Source


class Phase10AndPhase11DepValidatorTests(unittest.TestCase):
    def test_shared_origin_detected_and_unproven_independence_stays_unknown(self) -> None:
        ts = "2026-12-09T19:15:00Z"
        dep_graph = SourceDependencyGraph()
        dep_graph.link_origin("src-a", "paper-101")
        dep_graph.link_origin("src-b", "paper-101")

        shared = dep_graph.assess_source_set_independence(("src-a", "src-b"), ts)
        self.assertEqual(shared["independence_state"], "SHARED_ORIGIN_DEPENDENT")
        self.assertEqual(shared["shared_origins"], {"paper-101": ["src-a", "src-b"]})

        unlinked = dep_graph.assess_source_set_independence(("src-x", "src-y"), ts)
        self.assertEqual(unlinked["independence_state"], "UNKNOWN")

    def test_validator_preserves_unknown_without_evidence_and_blocks_builder_requests(self) -> None:
        ts = "2026-12-09T19:20:00Z"
        claims = ClaimEngine()
        evidence = EvidenceRegistry()
        sources = SourceRegistry()
        deps = SourceDependencyGraph()

        claims.register_claim(Claim("cl-no-ev", "Unbacked claim", "tk-1", "ag-1", ts))
        validator = IndependentValidator("INDEP_VAL_01", claims, evidence, sources, deps)

        res_unknown = validator.validate_claim("vr-1", "cl-no-ev", ts, "AUDIT_CLIENT")
        self.assertEqual(res_unknown.status, "UNKNOWN")
        self.assertFalse(res_unknown.verified)

        res_builder = validator.validate_claim("vr-2", "cl-no-ev", ts, "BUILDER_V3_4")
        self.assertEqual(res_builder.status, "REJECTED")
        self.assertFalse(res_builder.verified)

        sources.register_source(Source("src-1", "DOC", "uri://1", ts, "1" * 64))
        claims.register_claim(Claim("cl-ev", "Claim with source & ev", "tk-1", "ag-1", ts, source_ids=("src-1",)))
        evidence.register_evidence(Evidence("ev-1", "HASH", "2" * 64, "src-1", "cl-ev", ts, ts))
        res_pending = validator.validate_claim("vr-3", "cl-ev", ts, "AUDIT_CLIENT")
        self.assertEqual(res_pending.status, "PENDING_INDEPENDENT_REVIEW")
        self.assertFalse(res_pending.verified)


if __name__ == "__main__":
    unittest.main(verbosity=2)
