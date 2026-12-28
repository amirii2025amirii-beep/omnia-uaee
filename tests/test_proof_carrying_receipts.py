from __future__ import annotations

import unittest

from omnia_dev_engine.trust_core_v1.receipt_generator import (
    EPISTEMIC_STATUSES,
    EvidenceReceiptGenerator,
    ProofCarryingReceiptError,
)

TS = "2026-12-28T21:00:00Z"
AGENT = {"agent_id": "ag-1", "provider": "local", "model": "qwen-test"}


def base_gen() -> EvidenceReceiptGenerator:
    return EvidenceReceiptGenerator()


class ProofCarryingReceiptsTests(unittest.TestCase):
    """Phase 101 - per-claim epistemic_status, fail-closed (design 041 S5)."""

    def test_only_three_literals_defined(self) -> None:
        self.assertEqual(EPISTEMIC_STATUSES, ("OBSERVED", "INFERRED", "UNKNOWN"))

    def test_mixed_statuses_happy_path(self) -> None:
        gen = base_gen()
        rec = gen.build_receipt(
            receipt_id="rcp-pc-1",
            task_id="tk-1",
            agent=AGENT,
            created_at=TS,
            claims=[
                {"claim_id": "cl-1", "epistemic_status": "OBSERVED",
                 "evidence_ids": ["ev-1"]},
                {"claim_id": "cl-2", "epistemic_status": "INFERRED",
                 "derivation": "derived from ev-1 via rule r1"},
                {"claim_id": "cl-3"},  # missing field -> UNKNOWN
            ],
            evidence=[{"evidence_id": "ev-1"}],
        )
        self.assertTrue(gen.verify_reproducibility("rcp-pc-1"))
        self.assertEqual(rec["claims"][1]["epistemic_status"], "INFERRED")

    def test_observed_without_evidence_fails(self) -> None:
        gen = base_gen()
        with self.assertRaises(ProofCarryingReceiptError) as ctx:
            gen.build_receipt(
                receipt_id="rcp-pc-2", task_id="tk-1", agent=AGENT,
                created_at=TS,
                claims=[{"claim_id": "cl-1", "epistemic_status": "OBSERVED"}],
            )
        self.assertIn("PROOF_CARRYING_OBSERVED_NEEDS_EVIDENCE",
                      str(ctx.exception))

    def test_observed_with_unlinked_evidence_fails(self) -> None:
        gen = base_gen()
        with self.assertRaises(ProofCarryingReceiptError):
            gen.build_receipt(
                receipt_id="rcp-pc-3", task_id="tk-1", agent=AGENT,
                created_at=TS,
                claims=[{"claim_id": "cl-1", "epistemic_status": "OBSERVED",
                         "evidence_ids": ["ev-ghost"]}],
                evidence=[{"evidence_id": "ev-1"}],
            )

    def test_inferred_without_derivation_fails(self) -> None:
        gen = base_gen()
        with self.assertRaises(ProofCarryingReceiptError) as ctx:
            gen.build_receipt(
                receipt_id="rcp-pc-4", task_id="tk-1", agent=AGENT,
                created_at=TS,
                claims=[{"claim_id": "cl-1", "epistemic_status": "INFERRED"}],
            )
        self.assertIn("PROOF_CARRYING_INFERRED_NEEDS_DERIVATION",
                      str(ctx.exception))

    def test_bad_status_fails_closed(self) -> None:
        gen = base_gen()
        with self.assertRaises(ProofCarryingReceiptError) as ctx:
            gen.build_receipt(
                receipt_id="rcp-pc-5", task_id="tk-1", agent=AGENT,
                created_at=TS,
                claims=[{"claim_id": "cl-1", "epistemic_status": "VERIFIED"}],
            )
        self.assertIn("PROOF_CARRYING_BAD_STATUS:VERIFIED",
                      str(ctx.exception))

    def test_error_is_valueerror_backward_compatible(self) -> None:
        gen = base_gen()
        with self.assertRaises(ValueError):
            gen.build_receipt(
                receipt_id="rcp-pc-6", task_id="tk-1", agent=AGENT,
                created_at=TS,
                claims=[{"claim_id": "cl-1",
                         "epistemic_status": "observed"}],  # case-sensitive
            )

    def test_legacy_receipt_without_field_verifies(self) -> None:
        gen = base_gen()
        rec = gen.build_receipt(
            receipt_id="rcp-pc-7",
            task_id="tk-1",
            agent=AGENT,
            created_at=TS,
            claims=[{"claim_id": "cl-1", "status": "UNKNOWN"}],
            sources=[{"source_id": "src-1"}],
            evidence=[{"evidence_id": "ev-1"}],
        )
        self.assertNotIn("epistemic_status", rec["claims"][0])
        self.assertTrue(gen.verify_reproducibility("rcp-pc-7"))

    def test_tampering_epistemic_breaks_digest(self) -> None:
        gen = base_gen()
        gen.build_receipt(
            receipt_id="rcp-pc-8", task_id="tk-1", agent=AGENT, created_at=TS,
            claims=[{"claim_id": "cl-1", "epistemic_status": "INFERRED",
                     "derivation": "d1"}],
        )
        stored = gen._receipts["rcp-pc-8"]
        self.assertTrue(gen.verify_reproducibility("rcp-pc-8"))
        stored["claims"][0]["epistemic_status"] = "OBSERVED"
        self.assertFalse(gen.verify_reproducibility("rcp-pc-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
