import unittest
from types import SimpleNamespace

from omnia_dev_engine.trust_core_v1.independent_validator import IndependentValidator

FIXED_TS = "2026-01-01T00:00:00+00:00"


class FakeClaimEngine:
    def __init__(self, claims) -> None:
        self._claims = claims

    def get_claim(self, claim_id: str):
        return self._claims[claim_id]


class FakeEvidenceRegistry:
    def __init__(self, by_claim) -> None:
        self._by_claim = by_claim

    def by_claim(self, claim_id: str) -> list:
        return self._by_claim.get(claim_id, [])


class FakeSourceRegistry:
    def __init__(self, known_ids) -> None:
        self._known = set(known_ids)

    def get_source(self, source_id: str):
        if source_id not in self._known:
            raise KeyError(source_id)
        return SimpleNamespace(source_id=source_id)


class FakeDependencyGraph:
    def assess_source_set_independence(self, source_ids, evaluated_at) -> dict:
        return {"independence_state": "INDEPENDENT", "source_count": len(source_ids)}


def _claim(claim_id: str, source_ids=("s1",)):
    return claim_id, SimpleNamespace(claim_id=claim_id, source_ids=source_ids)


def _make(claims, evidence_by_claim, known_source_ids) -> IndependentValidator:
    return IndependentValidator(
        verifier_id="verifier-1",
        claim_engine=FakeClaimEngine(dict(claims)),
        evidence_registry=FakeEvidenceRegistry(evidence_by_claim),
        source_registry=FakeSourceRegistry(known_source_ids),
        dependency_graph=FakeDependencyGraph(),
    )


class TestIndependentValidator(unittest.TestCase):
    def test_rejects_builder_self_none_verifier(self) -> None:
        for bad in ("BUILDER-1", "self", "none"):
            with self.assertRaises(ValueError):
                _make([], {}, set()).__init__(verifier_id=bad,
                    claim_engine=FakeClaimEngine({}),
                    evidence_registry=FakeEvidenceRegistry({}),
                    source_registry=FakeSourceRegistry(set()),
                    dependency_graph=FakeDependencyGraph(),
                )

    def test_self_verification_request_rejected(self) -> None:
        cid, c = _claim("c1")
        v = _make([(cid, c)], {cid: [SimpleNamespace(evidence_id="ev-1")]}, {"s1"})
        res = v.validate_claim(verification_id="v1", claim_id=cid, evaluated_at=FIXED_TS, requested_by="BUILDER-1")
        self.assertEqual(res.status, "REJECTED")
        self.assertFalse(res.verified)
        self.assertIn("SELF_VERIFICATION_REQUEST_REJECTED", res.reasons)

    def test_insufficient_source_or_evidence_preserves_unknown(self) -> None:
        cid, c_no_sources = _claim("c1", source_ids=())
        v = _make([(cid, c_no_sources)], {cid: [SimpleNamespace(evidence_id="ev-1")]}, set())
        res = v.validate_claim(verification_id="v1", claim_id=cid, evaluated_at=FIXED_TS, requested_by="reviewer-1")
        self.assertEqual(res.status, "UNKNOWN")
        self.assertIn("INSUFFICIENT_SOURCE_OR_EVIDENCE_PRESERVES_UNKNOWN", res.reasons)

        cid2, c2 = _claim("c2")
        v2 = _make([(cid2, c2)], {}, {"s1"})
        res2 = v2.validate_claim(verification_id="v2", claim_id=cid2, evaluated_at=FIXED_TS, requested_by="reviewer-1")
        self.assertEqual(res2.status, "UNKNOWN")

    def test_missing_registered_source_preserves_unknown(self) -> None:
        cid, c = _claim("c1", source_ids=("s1", "s2"))
        v = _make([(cid, c)], {cid: [SimpleNamespace(evidence_id="ev-1")]}, {"s1"})
        res = v.validate_claim(verification_id="v1", claim_id=cid, evaluated_at=FIXED_TS, requested_by="reviewer-1")
        self.assertEqual(res.status, "UNKNOWN")
        self.assertIn("MISSING_REGISTERED_SOURCE", res.reasons)
        self.assertEqual(res.metadata["missing_sources"], ["s2"])

    def test_pending_review_without_attestation(self) -> None:
        cid, c = _claim("c1")
        v = _make([(cid, c)], {cid: [SimpleNamespace(evidence_id="ev-1")]}, {"s1"})
        res = v.validate_claim(verification_id="v1", claim_id=cid, evaluated_at=FIXED_TS, requested_by="reviewer-1")
        self.assertEqual(res.status, "PENDING_INDEPENDENT_REVIEW")
        self.assertFalse(res.verified)
        self.assertIn("AWAITING_EXTERNAL_ATTESTATION", res.reasons)
        self.assertIn("SOURCES_PRESENT:1", res.reasons)
        self.assertIn("EVIDENCE_COUNT:1", res.reasons)
        self.assertIn("SOURCE_INDEPENDENCE:INDEPENDENT", res.reasons)

    def test_attestation_removes_waiting_reason_but_not_verified(self) -> None:
        cid, c = _claim("c1")
        v = _make([(cid, c)], {cid: [SimpleNamespace(evidence_id="ev-1")]}, {"s1"})
        res = v.validate_claim(verification_id="v1", claim_id=cid, evaluated_at=FIXED_TS, requested_by="reviewer-1", external_attestation_present=True)
        self.assertNotIn("AWAITING_EXTERNAL_ATTESTATION", res.reasons)
        self.assertFalse(res.verified)


if __name__ == "__main__":
    unittest.main()
