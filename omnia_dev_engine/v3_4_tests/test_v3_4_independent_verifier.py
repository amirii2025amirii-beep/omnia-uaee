from __future__ import annotations

import hashlib
from pathlib import Path
import tempfile
import unittest

from omnia_dev_engine.v3_4_generated.independent_verifier_contract import (
    EvidenceItem,
    IndependentVerifierProtocol,
    VerificationDecision,
    VerificationRequest,
    default_unverified_decision,
)


class _StrictIndependentVerifierSimulator(IndependentVerifierProtocol):
    """Test double simulating an external verifier authority (never self-verifies)."""

    def __init__(self, verifier_id: str = "EXT_AUDIT_REF_01") -> None:
        self.verifier_id = verifier_id

    def evaluate(self, request: VerificationRequest) -> VerificationDecision:
        if not request.requested_by or request.requested_by.strip().upper().startswith("BUILDER"):
            return VerificationDecision(
                build_id=request.build_id,
                verifier_id=self.verifier_id,
                status="REJECTED",
                verified=False,
                reasons=("SELF_VERIFICATION_OR_INVALID_REQUESTER",),
            )

        if not request.evidence_items:
            return VerificationDecision(
                build_id=request.build_id,
                verifier_id=self.verifier_id,
                status="REJECTED",
                verified=False,
                reasons=("EMPTY_EVIDENCE_SET",),
            )

        reasons: list[str] = []
        for item in request.evidence_items:
            path = Path(item.artifact_path)
            if not path.is_file():
                reasons.append(f"MISSING_ARTIFACT:{item.role}")
                continue
            actual_sha = hashlib.sha256(path.read_bytes()).hexdigest()
            if actual_sha != item.expected_sha256:
                reasons.append(f"SHA256_MISMATCH:{item.role}")

        log_path = Path(request.isolated_test_log_path)
        if not log_path.is_file():
            reasons.append("MISSING_ISOLATED_TEST_LOG")

        if reasons:
            return VerificationDecision(
                build_id=request.build_id,
                verifier_id=self.verifier_id,
                status="REJECTED",
                verified=False,
                reasons=tuple(reasons),
            )

        # Even in a test simulator, builder output remains non-VERIFIED unless
        # an external authority attestation flow is explicitly executed and audited.
        return VerificationDecision(
            build_id=request.build_id,
            verifier_id=self.verifier_id,
            status="PENDING_INDEPENDENT_REVIEW",
            verified=False,
            reasons=("AWAITING_EXTERNAL_ATTESTATION_SIGN_OFF",),
        )


class V34IndependentVerifierContractTests(unittest.TestCase):
    def test_default_decision_prevents_self_verification(self) -> None:
        decision = default_unverified_decision("B_SELF_01")
        self.assertFalse(decision.verified)
        self.assertEqual(decision.verifier_id, "NONE")
        self.assertEqual(decision.status, "PENDING_INDEPENDENT_REVIEW")

    def test_builder_self_request_is_rejected_with_verified_false(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            art = tmp_path / "mod.py"
            art.write_text("X = 1\n", encoding="utf-8")
            log_file = tmp_path / "tests.log"
            log_file.write_text("OK\n", encoding="utf-8")

            req = VerificationRequest(
                build_id="B_SELF_REQ",
                builder_version="v3.4",
                evidence_items=(
                    EvidenceItem(
                        artifact_path=str(art),
                        expected_sha256=hashlib.sha256(art.read_bytes()).hexdigest(),
                        role="module",
                    ),
                ),
                isolated_test_log_path=str(log_file),
                requested_by="BUILDER_ENGINE_V3_4",
            )
            sim = _StrictIndependentVerifierSimulator()
            decision = sim.evaluate(req)
            self.assertEqual(decision.status, "REJECTED")
            self.assertFalse(decision.verified)
            self.assertIn("SELF_VERIFICATION_OR_INVALID_REQUESTER", decision.reasons)

    def test_invalid_hash_is_rejected_and_keeps_verified_false(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            art = tmp_path / "mod.py"
            art.write_text("X = 1\n", encoding="utf-8")
            log_file = tmp_path / "tests.log"
            log_file.write_text("OK\n", encoding="utf-8")

            req = VerificationRequest(
                build_id="B_BAD_HASH",
                builder_version="v3.4",
                evidence_items=(
                    EvidenceItem(
                        artifact_path=str(art),
                        expected_sha256="f" * 64,
                        role="module",
                    ),
                ),
                isolated_test_log_path=str(log_file),
                requested_by="AUDIT_COORDINATOR",
            )
            sim = _StrictIndependentVerifierSimulator()
            decision = sim.evaluate(req)
            self.assertEqual(decision.status, "REJECTED")
            self.assertFalse(decision.verified)
            self.assertIn("SHA256_MISMATCH:module", decision.reasons)

    def test_valid_evidence_still_keeps_verified_false_without_attestation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            art = tmp_path / "mod.py"
            art.write_text("X = 1\n", encoding="utf-8")
            log_file = tmp_path / "tests.log"
            log_file.write_text("OK\n", encoding="utf-8")

            req = VerificationRequest(
                build_id="B_VALID_EVIDENCE",
                builder_version="v3.4",
                evidence_items=(
                    EvidenceItem(
                        artifact_path=str(art),
                        expected_sha256=hashlib.sha256(art.read_bytes()).hexdigest(),
                        role="module",
                    ),
                ),
                isolated_test_log_path=str(log_file),
                requested_by="AUDIT_COORDINATOR",
            )
            sim = _StrictIndependentVerifierSimulator()
            decision = sim.evaluate(req)
            self.assertFalse(decision.verified)
            self.assertEqual(decision.status, "PENDING_INDEPENDENT_REVIEW")


if __name__ == "__main__":
    unittest.main(verbosity=2)
