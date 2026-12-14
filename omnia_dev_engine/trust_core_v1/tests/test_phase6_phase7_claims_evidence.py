from __future__ import annotations

import unittest

from omnia_dev_engine.trust_core_v1.claim_engine import ClaimEngine
from omnia_dev_engine.trust_core_v1.evidence_registry import EvidenceRegistry
from omnia_dev_engine.trust_core_v1.universal_data_model import Claim, Evidence


class Phase6AndPhase7ClaimsEvidenceTests(unittest.TestCase):
    def test_claim_keeps_unknown_and_blocks_consensus_only_verification(self) -> None:
        ts = "2026-12-09T18:45:00Z"
        engine = ClaimEngine()
        c1 = Claim("cl-1", "Candidate assertion", "tk-1", "ag-1", ts)
        c2 = Claim("cl-2", "Counter assertion", "tk-1", "ag-2", ts)
        engine.register_claim(c1)
        engine.register_claim(c2)
        engine.link_relation("cl-2", "CONTRADICTS", "cl-1")

        self.assertEqual(engine.get_claim("cl-1").status, "UNKNOWN")
        self.assertEqual(engine.relations(), (("cl-2", "CONTRADICTS", "cl-1"),))

        # Multiple supporting agents without evidence or external attestation cannot set VERIFIED.
        with self.assertRaises(ValueError):
            engine.transition_status(
                "cl-1",
                recorded_at="2026-12-09T18:46:00Z",
                next_status="VERIFIED",
                supporting_agents=("ag-2", "ag-3", "ag-4"),
                has_external_attestation=False,
            )

        supported = engine.transition_status(
            "cl-1",
            recorded_at="2026-12-09T18:47:00Z",
            next_status="SUPPORTED",
            evidence_ids=("ev-1",),
            supporting_agents=("ag-2",),
        )
        self.assertEqual(supported.status, "SUPPORTED")
        self.assertEqual(len(engine.history("cl-1")), 2)

    def test_evidence_registration_linking_and_expiration_check(self) -> None:
        ts = "2026-12-09T18:50:00Z"
        reg = EvidenceRegistry()
        ev = Evidence(
            evidence_id="ev-1",
            evidence_type="FILE_DIGEST",
            content_hash="c" * 64,
            source_id="src-1",
            claim_id="cl-1",
            observed_at=ts,
            collected_at=ts,
            valid_from="2026-12-01T00:00:00Z",
            valid_until="2026-12-10T00:00:00Z",
        )
        reg.register_evidence(ev)
        self.assertEqual(reg.get_evidence("ev-1").verification_status, "UNKNOWN")
        self.assertFalse(reg.is_expired_at("ev-1", "2026-12-09T18:55:00Z"))
        self.assertTrue(reg.is_expired_at("ev-1", "2026-12-11T00:00:00Z"))
        self.assertEqual(len(reg.by_claim("cl-1")), 1)
        self.assertEqual(len(reg.by_source("src-1")), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
