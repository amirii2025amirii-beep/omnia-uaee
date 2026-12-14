from __future__ import annotations

import unittest

from omnia_dev_engine.trust_core_v1.claim_engine import ClaimEngine
from omnia_dev_engine.trust_core_v1.contradiction_detector import ContradictionDetector
from omnia_dev_engine.trust_core_v1.evidence_registry import EvidenceRegistry
from omnia_dev_engine.trust_core_v1.temporal_validator import TemporalValidator
from omnia_dev_engine.trust_core_v1.universal_data_model import Claim, Evidence


class Phase12AndPhase13TemporalContradictionTests(unittest.TestCase):
    def test_temporal_validator_detects_expired_and_invalid_intervals(self) -> None:
        ts = "2026-12-09T19:30:00Z"
        ev_reg = EvidenceRegistry()
        ev_reg.register_evidence(
            Evidence(
                evidence_id="ev-expired",
                evidence_type="SNAPSHOT",
                content_hash="1" * 64,
                source_id="src-1",
                claim_id="cl-1",
                observed_at="2026-01-01T00:00:00Z",
                collected_at="2026-01-01T01:00:00Z",
                valid_from="2026-01-01T00:00:00Z",
                valid_until="2026-02-01T00:00:00Z",
            )
        )
        t_val = TemporalValidator(ev_reg)
        res = t_val.evaluate_evidence("ev-expired", ts)
        self.assertFalse(res.is_valid)
        self.assertIn("EXPIRED_EVIDENCE", res.reasons)

    def test_contradiction_detector_records_claim_and_evidence_conflicts(self) -> None:
        ts = "2026-12-09T19:35:00Z"
        claims = ClaimEngine()
        ev_reg = EvidenceRegistry()
        claims.register_claim(Claim("cl-1", "Claim A", "tk-1", "ag-1", ts))
        claims.register_claim(Claim("cl-2", "Claim B", "tk-1", "ag-2", ts))
        ev_reg.register_evidence(Evidence("ev-a", "HASH", "a" * 64, "src-a", "cl-1", ts, ts))
        ev_reg.register_evidence(Evidence("ev-b", "HASH", "b" * 64, "src-b", "cl-1", ts, ts))

        detector = ContradictionDetector(claims, ev_reg)
        detector.record_conflict("c-1", "CLAIM_CONTRADICTION", "cl-2", "cl-1", ts, "Direct claim opposition")
        found_ev = detector.scan_evidence_digest_conflicts(ts)

        self.assertEqual(len(found_ev), 1)
        self.assertEqual(len(detector.list_conflicts()), 2)
        self.assertIn(("cl-2", "CONTRADICTS", "cl-1"), claims.relations())


if __name__ == "__main__":
    unittest.main(verbosity=2)
