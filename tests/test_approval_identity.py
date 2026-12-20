import os
import sqlite3
import tempfile
import unittest

from omnia_dev_engine.trust_core_v1.approval_identity import (
    ApprovalAuthority,
    ApprovalError,
)
from omnia_dev_engine.trust_core_v1.compensation import (
    CompensationCycle,
)
from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner
from omnia_dev_engine.trust_core_v1.self_evolution import (
    SelfEvolutionCycle,
)


class TestApprovalIdentity(unittest.TestCase):
    def setUp(self):
        self.key = b"a" * 32
        self.approver_key = b"p" * 32
        self.signer = ReceiptSigner(self.key)
        self.authority = ApprovalAuthority(":memory:", self.signer,
                                          self.approver_key)
        fd, self.db = tempfile.mkstemp(suffix=".sqlite3")
        os.close(fd)
        os.unlink(self.db)
        self.paths = [self.db]
        self.db_authority = None

    def tearDown(self):
        for p in self.paths:
            if os.path.exists(p):
                os.unlink(p)

    def _file_authority(self):
        self.db_authority = ApprovalAuthority(self.db, self.signer,
                                              self.approver_key)
        return self.db_authority

    def _decide(self, authority, verdict="APPROVED", cycle_id="cyc-1",
                stage="EXECUTE", approver_id="human-operator"):
        ch = authority.issue_challenge(cycle_id=cycle_id, stage=stage,
                                       approver_id=approver_id)
        alg, proof = authority.proof_for(ch)
        return authority.submit_decision(challenge=ch, proof_alg=alg,
                                         proof=proof, verdict=verdict)

    # ---- happy path -----------------------------------------------------

    def test_full_challenge_flow_and_gate_once(self):
        authority = self._file_authority()
        dec = self._decide(authority)
        self.assertEqual(dec.verdict, "APPROVED")
        self.assertEqual(dec.method, "CHALLENGE_RESPONSE")
        self.assertTrue(dec.signature and dec.signature_alg)
        v = authority.verify_decision(dec)
        self.assertTrue(v["valid"])
        self.assertTrue(v["hash_valid"] and v["signature_valid"]
                        and v["proof_valid"])
        req = {"cycle_id": "cyc-1", "stage": "EXECUTE",
               "actor_id": "omnia-executor",
               "approval_ref": dec.decision_id}
        self.assertEqual(authority.gate(req), "APPROVED")
        # at-most-once: the decision is consumed after first use
        self.assertEqual(authority.gate(req), "DENIED")
        self.assertEqual(len(authority.pending_challenges()), 0)
        self.assertEqual(len(authority.decisions()), 1)

    def test_denied_verdict_gate_denied(self):
        authority = self._file_authority()
        dec = self._decide(authority, verdict="DENIED")
        req = {"cycle_id": "cyc-1", "stage": "EXECUTE",
               "actor_id": "omnia-executor",
               "approval_ref": dec.decision_id}
        self.assertEqual(authority.gate(req), "DENIED")

    # ---- fail-closed submission ----------------------------------------

    def test_wrong_proof_refused(self):
        authority = self._file_authority()
        ch = authority.issue_challenge(cycle_id="cyc-1", stage="EXECUTE",
                                       approver_id="human-operator")
        other = ReceiptSigner(b"z" * 32)
        alg, bad_proof = other.sign(ch)
        with self.assertRaises(ApprovalError) as ctx:
            authority.submit_decision(challenge=ch, proof_alg=alg,
                                      proof=bad_proof, verdict="APPROVED")
        self.assertEqual(str(ctx.exception), "PROOF_INVALID")
        # the challenge is still pending after a failed attempt
        self.assertEqual(len(authority.pending_challenges()), 1)

    def test_unknown_and_replayed_challenges_refused(self):
        authority = self._file_authority()
        with self.assertRaises(ApprovalError) as ctx:
            authority.submit_decision(challenge="deadbeef",
                                      proof_alg="HMAC-SHA256",
                                      proof="00", verdict="APPROVED")
        self.assertEqual(str(ctx.exception), "UNKNOWN_CHALLENGE")
        ch = authority.issue_challenge(cycle_id="cyc-1", stage="EXECUTE",
                                       approver_id="human-operator")
        alg, proof = authority.proof_for(ch)
        authority.submit_decision(challenge=ch, proof_alg=alg,
                                  proof=proof, verdict="APPROVED")
        with self.assertRaises(ApprovalError) as ctx:
            authority.submit_decision(challenge=ch, proof_alg=alg,
                                      proof=proof, verdict="APPROVED")
        self.assertEqual(str(ctx.exception), "CHALLENGE_ALREADY_CONSUMED")

    def test_invalid_verdict_and_constructor_validation(self):
        authority = self._file_authority()
        ch = authority.issue_challenge(cycle_id="cyc-1", stage="EXECUTE",
                                       approver_id="human-operator")
        alg, proof = authority.proof_for(ch)
        with self.assertRaises(ValueError):
            authority.submit_decision(challenge=ch, proof_alg=alg,
                                      proof=proof, verdict="MAYBE")
        with self.assertRaises(ValueError):
            ApprovalAuthority("", self.signer, self.approver_key)
        with self.assertRaises(ValueError):
            ApprovalAuthority(self.db, "not-a-signer", self.approver_key)
        with self.assertRaises(ValueError):
            ApprovalAuthority(self.db, self.signer, b"short")
        with self.assertRaises(ValueError):
            authority.issue_challenge(cycle_id="", stage="EXECUTE",
                                      approver_id="x")

    # ---- gate binding / tamper -----------------------------------------

    def test_gate_rejects_wrong_binding_and_self_approval(self):
        authority = self._file_authority()
        dec = self._decide(authority)
        # wrong cycle
        self.assertEqual(authority.gate(
            {"cycle_id": "other", "stage": "EXECUTE",
             "actor_id": "omnia-executor",
             "approval_ref": dec.decision_id}), "DENIED")
        # wrong stage
        self.assertEqual(authority.gate(
            {"cycle_id": "cyc-1", "stage": "EXECUTE_COMPENSATION",
             "actor_id": "omnia-executor",
             "approval_ref": dec.decision_id}), "DENIED")
        # self-approval: requesting actor == approver
        self.assertEqual(authority.gate(
            {"cycle_id": "cyc-1", "stage": "EXECUTE",
             "actor_id": "human-operator",
             "approval_ref": dec.decision_id}), "DENIED")
        # unknown ref / malformed req
        self.assertEqual(authority.gate(
            {"cycle_id": "cyc-1", "stage": "EXECUTE",
             "actor_id": "omnia-executor",
             "approval_ref": "nonexistent"}), "DENIED")
        self.assertEqual(authority.gate("not-a-dict"), "DENIED")
        # the correct request is STILL approvable — none of the failed
        # attempts consumed the decision
        self.assertEqual(authority.gate(
            {"cycle_id": "cyc-1", "stage": "EXECUTE",
             "actor_id": "omnia-executor",
             "approval_ref": dec.decision_id}), "APPROVED")

    def test_tampered_decision_json_rejected(self):
        authority = self._file_authority()
        dec = self._decide(authority)
        conn = sqlite3.connect(self.db)
        conn.execute(
            "UPDATE approval_decisions SET decision_json = "
            "replace(decision_json, 'APPROVED', 'APPROVEDX')")
        conn.commit()
        conn.close()
        req = {"cycle_id": "cyc-1", "stage": "EXECUTE",
               "actor_id": "omnia-executor",
               "approval_ref": dec.decision_id}
        self.assertEqual(authority.gate(req), "DENIED")

    def test_verify_decision_detects_wrong_signer(self):
        authority = self._file_authority()
        dec = self._decide(authority)
        forged_authority = ApprovalAuthority(":memory:",
                                             ReceiptSigner(b"f" * 32),
                                             self.approver_key)
        v = forged_authority.verify_decision(dec)
        self.assertFalse(v["signature_valid"])
        self.assertFalse(v["valid"])
        self.assertTrue(v["hash_valid"] and v["proof_valid"])

    # ---- cycle integration ----------------------------------------------

    def test_compensation_cycle_with_authority_gate(self):
        authority = self._file_authority()
        cycle = CompensationCycle(
            cycle_id="comp-cyc", signer=self.signer,
            code_version="v0.5-p89", approval_gate=authority.gate)
        cycle.transition(actor_id="observer", input_digest="i",
                         output_digest="o", validation="PASS")
        cycle.transition(actor_id="planner", input_digest="i",
                         output_digest="o", validation="PASS")
        cycle.transition(actor_id="planner", input_digest="i",
                         output_digest="o", validation="PASS")
        dec = self._decide(authority, cycle_id="comp-cyc",
                           stage="EXECUTE_COMPENSATION")
        cycle.ensure_approved(actor_id="compensator",
                              approval_ref=dec.decision_id)
        # ensure_approved only pre-flights + caches the one-shot verdict;
        # the stage advances on the transition into EXECUTE_COMPENSATION
        cycle.transition(actor_id="compensator",
                         input_digest="i", output_digest="o",
                         validation="PASS", approval_ref=dec.decision_id)
        self.assertEqual(cycle.status()["stage"],
                         "EXECUTE_COMPENSATION")
        # a SECOND cycle cannot reuse the same decision
        cycle2 = CompensationCycle(
            cycle_id="comp-cyc-2", signer=self.signer,
            approval_gate=authority.gate)
        for _ in range(3):
            cycle2.transition(actor_id="planner", input_digest="i",
                              output_digest="o", validation="PASS")
        with self.assertRaises(Exception) as ctx:
            cycle2.ensure_approved(actor_id="compensator",
                                   approval_ref=dec.decision_id)
        self.assertEqual(str(ctx.exception), "APPROVAL_DENIED")

    def test_self_evolution_cycle_with_authority_gate(self):
        authority = self._file_authority()
        cycle = SelfEvolutionCycle(cycle_id="se-cyc", signer=self.signer,
                                   approval_gate=authority.gate)
        for _ in range(3):
            cycle.transition(actor_id="planner", input_digest="i",
                             output_digest="o", validation="PASS")
        dec = self._decide(authority, cycle_id="se-cyc", stage="EXECUTE")
        cycle.ensure_approved(actor_id="omnia-executor",
                              approval_ref=dec.decision_id)
        # ensure_approved only pre-flights + caches the one-shot verdict;
        # the stage advances on the transition into EXECUTE
        cycle.transition(actor_id="omnia-executor",
                         input_digest="i", output_digest="o",
                         validation="PASS", approval_ref=dec.decision_id)
        self.assertEqual(cycle.status()["stage"], "EXECUTE")


if __name__ == "__main__":
    unittest.main()
