import unittest
from types import SimpleNamespace

from omnia_dev_engine.trust_core_v1.contradiction_detector import (
    ContradictionDetector,
    ContradictionRecord,
)

FIXED_TS = "2026-01-01T00:00:00+00:00"


class FakeClaimEngine:
    def __init__(self) -> None:
        self.relations = []

    def link_relation(self, left_id: str, relation: str, right_id: str) -> None:
        self.relations.append((left_id, relation, right_id))


class FakeEvidenceRegistry:
    def __init__(self, evidences) -> None:
        self._evidence = {e.evidence_id: e for e in evidences}

    def get_evidence(self, evidence_id: str):
        return self._evidence[evidence_id]


def _ev(evidence_id: str, claim_id: str, content_hash: str):
    return SimpleNamespace(evidence_id=evidence_id, claim_id=claim_id, content_hash=content_hash)


class TestContradictionRecord(unittest.TestCase):
    def test_rejects_empty_summary(self) -> None:
        with self.assertRaises(ValueError):
            ContradictionRecord(
                conflict_id="c1", conflict_type="CLAIM_CONTRADICTION",
                left_id="a", right_id="b", detected_at=FIXED_TS, summary="   ",
            )

    def test_rejects_empty_timestamp(self) -> None:
        with self.assertRaises(ValueError):
            ContradictionRecord(
                conflict_id="c1", conflict_type="CLAIM_CONTRADICTION",
                left_id="a", right_id="b", detected_at="", summary="s",
            )


class TestContradictionDetector(unittest.TestCase):
    def _detector(self, evidences=()):
        claim = FakeClaimEngine()
        det = ContradictionDetector(claim_engine=claim, evidence_registry=FakeEvidenceRegistry(list(evidences)))
        return det, claim

    def test_record_conflict_persists_and_is_frozen(self) -> None:
        det, _ = self._detector()
        rec = det.record_conflict("c1", "EVIDENCE_DIGEST_CONFLICT", "e1", "e2", FIXED_TS, "mismatch")
        self.assertIsInstance(rec, ContradictionRecord)
        self.assertEqual(len(det.list_conflicts()), 1)
        with self.assertRaises(Exception):
            rec.summary = "tamper"

    def test_duplicate_conflict_id_rejected(self) -> None:
        det, _ = self._detector()
        det.record_conflict("c1", "EVIDENCE_DIGEST_CONFLICT", "e1", "e2", FIXED_TS, "a")
        with self.assertRaises(ValueError):
            det.record_conflict("c1", "EVIDENCE_DIGEST_CONFLICT", "e3", "e4", FIXED_TS, "b")

    def test_claim_conflict_links_relation(self) -> None:
        det, claim = self._detector()
        det.record_conflict("c1", "CLAIM_CONTRADICTION", "claim-a", "claim-b", FIXED_TS, "opposing claims")
        self.assertEqual(claim.relations, [("claim-a", "CONTRADICTS", "claim-b")])

    def test_non_claim_conflict_does_not_link(self) -> None:
        det, claim = self._detector()
        det.record_conflict("c1", "EVIDENCE_DIGEST_CONFLICT", "e1", "e2", FIXED_TS, "digests differ")
        self.assertEqual(claim.relations, [])

    def test_scan_detects_digest_conflict_once(self) -> None:
        det, _ = self._detector([
            _ev("e1", "claim-1", "hash-a"),
            _ev("e2", "claim-1", "hash-b"),
        ])
        found = det.scan_evidence_digest_conflicts(FIXED_TS)
        self.assertEqual(len(found), 1)
        rec = found[0]
        self.assertEqual(rec.conflict_type, "EVIDENCE_DIGEST_CONFLICT")
        self.assertEqual((rec.left_id, rec.right_id), ("e1", "e2"))
        self.assertIn("claim-1", rec.summary)
        self.assertEqual(det.scan_evidence_digest_conflicts(FIXED_TS), [])
        self.assertEqual(len(det.list_conflicts()), 1)

    def test_scan_ignores_consistent_and_single_evidence(self) -> None:
        det, _ = self._detector([
            _ev("e1", "claim-1", "hash-a"),
            _ev("e2", "claim-1", "hash-a"),
            _ev("e3", "claim-2", "hash-x"),
        ])
        self.assertEqual(det.scan_evidence_digest_conflicts(FIXED_TS), [])
        self.assertEqual(det.list_conflicts(), ())


if __name__ == "__main__":
    unittest.main()
