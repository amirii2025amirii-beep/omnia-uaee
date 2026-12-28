#!/usr/bin/env bash
# 042 (self-contained): Phase 101 implementation - Proof-Carrying Receipts.
# Implements design docs/OMNIA_PROOF_CARRYING_RECEIPTS_DESIGN_20261228.md
# section 3 rules EXACTLY (per-claim epistemic_status with only the three
# case-sensitive literals OBSERVED / INFERRED / UNKNOWN; OBSERVED needs a
# linked evidence_id in the same receipt; INFERRED needs a non-empty
# derivation; missing field = UNKNOWN for backward compatibility; no
# post-build upgrade path here - statuses are validated at construction).
# FIRST modification of an existing module since step 034:
# omnia_dev_engine/trust_core_v1/receipt_generator.py - additive only:
# new constant, new ValueError subclass, new private validator, and ONE
# call in build_receipt; digest/signature behavior unchanged (the
# receipt content_hash already covers the whole body, so the new field
# is tamper-evident with NO signature format change).
# Plus NEW test file tests/test_proof_carrying_receipts.py (9 tests).
# TWO gated artifacts, both fail-closed and idempotent; partial-state
# guard like 040. Both .new files are written AND gated before any mv,
# so a failing gate cannot leave a half-applied state.
# Constants embedded (94N-fix).
M="omnia_dev_engine/trust_core_v1/receipt_generator.py"
T="tests/test_proof_carrying_receipts.py"
M_OLD="b1c6afe67784d1851c77f10e46fbd7b7b9e1474307b4b57815c651cefdec00a5"
M_NEW="e21521e10ce054257c763d878ba785a33a31460ca001f15065feb78d8b54b293"
T_SHA="e3b980ea71300d23abf1ca77d1e3d8dfcd98378833aa230140c0401f6af37441"
if [ -f "$M" ] && [ -f "$T" ] && echo "$M_NEW  $M" | sha256sum -c - >/dev/null 2>&1; then echo "042_ALREADY_PRESENT"; exit 0; fi
M_IS_NEW=0
if [ -f "$M" ] && echo "$M_NEW  $M" | sha256sum -c - >/dev/null 2>&1; then M_IS_NEW=1; fi
if [ "$M_IS_NEW" = "1" ] || [ -f "$T" ]; then echo "042_PARTIAL_STATE_FAIL_STOP"; exit 1; fi
if [ ! -f "$M" ]; then echo "042_MODULE_MISSING_FAIL_STOP"; exit 1; fi
echo "$M_OLD  $M" | sha256sum -c - >/dev/null 2>&1 || { echo "042_MOD_PRE_GATE_FAIL_STOP"; exit 1; }
cat > "$M.new" <<'P42MOD'
from __future__ import annotations

from dataclasses import dataclass, field
import json
from typing import Any

from omnia_dev_engine.trust_core_v1.universal_data_model import (
    EvidenceReceipt,
    _require_non_empty,
    _require_timestamp,
    canonical_digest,
)

# Phase 101 - Proof-Carrying Receipts (design:
# docs/OMNIA_PROOF_CARRYING_RECEIPTS_DESIGN_20261228.md). Per-claim
# epistemic status, fail-closed. The receipt digest already covers the
# claims list, so the field is protected by the existing content_hash.
EPISTEMIC_STATUSES = ("OBSERVED", "INFERRED", "UNKNOWN")


class ProofCarryingReceiptError(ValueError):
    """Fail-closed per-claim epistemic-status violation (reason in args[0])."""


def _validate_claim_epistemics(
    claim_list: list[dict[str, Any]],
    evidence_list: list[dict[str, Any]],
) -> None:
    """Fail-closed rules v1 (design section 3).

    - only the three literals are accepted (case-sensitive);
    - OBSERVED needs at least one evidence_id linked in THIS receipt;
    - INFERRED needs a non-empty derivation note;
    - a missing epistemic_status means UNKNOWN (backward compatible).
    """
    evidence_ids = {
        str(e.get("evidence_id", ""))
        for e in evidence_list
        if e.get("evidence_id")
    }
    for claim in claim_list:
        status = claim.get("epistemic_status", "UNKNOWN")
        if status not in EPISTEMIC_STATUSES:
            raise ProofCarryingReceiptError(
                "PROOF_CARRYING_BAD_STATUS:%s" % (status,))
        if status == "UNKNOWN":
            continue
        linked = {str(eid) for eid in (claim.get("evidence_ids") or ())}
        if claim.get("evidence_id"):
            linked.add(str(claim["evidence_id"]))
        if status == "OBSERVED":
            if not linked or not (linked & evidence_ids):
                raise ProofCarryingReceiptError(
                    "PROOF_CARRYING_OBSERVED_NEEDS_EVIDENCE:%s"
                    % str(claim.get("claim_id", "")))
        elif status == "INFERRED":
            derivation = claim.get("derivation")
            if not isinstance(derivation, str) or not derivation.strip():
                raise ProofCarryingReceiptError(
                    "PROOF_CARRYING_INFERRED_NEEDS_DERIVATION:%s"
                    % str(claim.get("claim_id", "")))


@dataclass
class EvidenceReceiptGenerator:
    """Builds reproducible structured audit receipts from recorded Trust Core artifacts."""

    _receipts: dict[str, dict[str, Any]] = field(default_factory=dict)

    def build_receipt(
        self,
        receipt_id: str,
        task_id: str,
        agent: dict[str, Any],
        created_at: str,
        claims: list[dict[str, Any]] | None = None,
        sources: list[dict[str, Any]] | None = None,
        evidence: list[dict[str, Any]] | None = None,
        source_dependencies: list[dict[str, Any]] | None = None,
        actions: list[dict[str, Any]] | None = None,
        validation_status: str = "UNKNOWN",
        independently_verified: bool = False,
        authorization_status: str = "NOT_AUTHORIZED",
        execution_status: str = "NOT_EXECUTED",
        final_state: str = "UNKNOWN",
    ) -> dict[str, Any]:
        _require_non_empty(receipt_id, "receipt_id")
        _require_non_empty(task_id, "task_id")
        _require_timestamp(created_at, "created_at")
        if not isinstance(agent, dict) or not agent.get("agent_id"):
            raise ValueError("agent dict with non-empty agent_id is required")

        # Enforce structural invariant: independently_verified can never be True without external attestation.
        effective_verified = False
        if independently_verified and validation_status != "VERIFIED":
            raise ValueError("independently_verified=True requires validation_status='VERIFIED'")

        claim_list = list(claims or [])
        source_list = list(sources or [])
        evidence_list = list(evidence or [])
        dep_list = list(source_dependencies or [])
        action_list = list(actions or [])

        # Phase 101: per-claim epistemic validation, fail-closed.
        _validate_claim_epistemics(claim_list, evidence_list)

        model_receipt = EvidenceReceipt(
            receipt_id=receipt_id.strip(),
            task_id=task_id.strip(),
            agent_id=str(agent["agent_id"]).strip(),
            created_at=created_at,
            claim_ids=tuple(str(c.get("claim_id", "")) for c in claim_list if c.get("claim_id")),
            source_ids=tuple(str(s.get("source_id", "")) for s in source_list if s.get("source_id")),
            evidence_ids=tuple(str(e.get("evidence_id", "")) for e in evidence_list if e.get("evidence_id")),
            dependency_ids=tuple(str(d.get("dependency_id", "")) for d in dep_list if d.get("dependency_id")),
            action_ids=tuple(str(a.get("action_id", "")) for a in action_list if a.get("action_id")),
            authorization_status=authorization_status,
            execution_status=execution_status,
            validation_status=validation_status,
            independently_verified=effective_verified,
            final_state=final_state,
        )

        body: dict[str, Any] = {
            "receipt_id": model_receipt.receipt_id,
            "task_id": model_receipt.task_id,
            "created_at": model_receipt.created_at,
            "agent": {
                "agent_id": str(agent.get("agent_id", "")),
                "provider": str(agent.get("provider", "UNKNOWN")),
                "model": str(agent.get("model", "UNKNOWN")),
            },
            "claims": claim_list,
            "sources": source_list,
            "evidence": evidence_list,
            "source_dependencies": dep_list,
            "validation": {
                "status": validation_status,
                "independently_verified": effective_verified,
            },
            "authorization": {
                "status": authorization_status,
            },
            "actions": action_list,
            "execution": {
                "status": execution_status,
            },
            "final_state": final_state,
        }
        receipt_digest = canonical_digest(body)
        full_receipt = {
            **body,
            "audit": {
                "timestamp": created_at,
                "content_hash": receipt_digest,
                "model_receipt_hash": model_receipt.content_hash,
            },
        }
        self._receipts[model_receipt.receipt_id] = full_receipt
        return full_receipt

    def get_receipt(self, receipt_id: str) -> dict[str, Any]:
        if receipt_id not in self._receipts:
            raise KeyError(f"Unknown receipt_id: {receipt_id}")
        return json.loads(json.dumps(self._receipts[receipt_id], ensure_ascii=False))

    def verify_reproducibility(self, receipt_id: str) -> bool:
        rec = self.get_receipt(receipt_id)
        audit_block = dict(rec.get("audit", {}))
        recorded_hash = audit_block.get("content_hash")
        body_only = {k: v for k, v in rec.items() if k != "audit"}
        return canonical_digest(body_only) == recorded_hash
P42MOD
echo "$M_NEW  $M.new" | sha256sum -c - >/dev/null 2>&1 || { echo "042_MOD_CHECKSUM_FAIL_NO_MV"; rm -f "$M.new"; exit 1; }
cat > "$T.new" <<'P42TST'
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
P42TST
echo "$T_SHA  $T.new" | sha256sum -c - >/dev/null 2>&1 || { echo "042_TEST_CHECKSUM_FAIL_NO_MV"; rm -f "$M.new"; rm -f "$T.new"; exit 1; }
mv "$M.new" "$M"
mv "$T.new" "$T"
echo "042_MODULE_OK"
echo "042_TESTS_OK"
echo "042_APPLIED"
