import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, "/tmp/omnia")

from omnia_dev_engine.trust_core_v1.frontier_director import (
    ENTRY_PROPOSAL,
    ENTRY_VERDICT,
    VERDICT_REJECTED,
    VERDICT_SUBSTANTIATED,
    VERDICT_UNSUBSTANTIATED,
    ArchitectureResearchLedger,
    EvaluationComparator,
    FrontierDirectorError,
)
from omnia_dev_engine.trust_core_v1.frontier_director import (
    ComputeDispatchPlanner,
    ResearchDiscoveryStage,
)
from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner


class TestLedger(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="omnia92-")
        self.signer = ReceiptSigner(b"f" * 32)
        self.led = ArchitectureResearchLedger(
            os.path.join(self.tmp, "fd.sqlite3"), self.signer)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_proposal_born_unsubstantiated(self):
        e = self.led.record_proposal("pr-1", "Swarm merge",
                                     "Merge beats pick-best")
        self.assertEqual(e.entry_type, ENTRY_PROPOSAL)
        self.assertEqual(e.data["verdict"], VERDICT_UNSUBSTANTIATED)
        self.assertEqual(e.data["evidence"], [])
        self.assertEqual(self.led.latest_verdict("pr-1")["verdict"],
                         VERDICT_UNSUBSTANTIATED)

    def test_duplicate_proposal_refused(self):
        self.led.record_proposal("pr-1", "T", "H")
        with self.assertRaises(FrontierDirectorError) as ctx:
            self.led.record_proposal("pr-1", "T", "H")
        self.assertEqual(str(ctx.exception), "PROPOSAL_ALREADY_RECORDED")

    def test_proposal_validation(self):
        with self.assertRaises(FrontierDirectorError):
            self.led.record_proposal("", "T", "H")
        with self.assertRaises(FrontierDirectorError):
            self.led.record_proposal("p", "  ", "H")
        with self.assertRaises(FrontierDirectorError):
            self.led.record_proposal("p", "T", "")

    def test_substantiate_requires_evidence(self):
        self.led.record_proposal("pr-2", "T", "H")
        with self.assertRaises(FrontierDirectorError) as ctx:
            self.led.update_verdict("pr-2", VERDICT_SUBSTANTIATED)
        self.assertEqual(str(ctx.exception), "EVIDENCE_REQUIRED")

    def test_substantiate_with_evidence(self):
        self.led.record_proposal("pr-3", "T", "H")
        e = self.led.update_verdict(
            "pr-3", VERDICT_SUBSTANTIATED,
            evidence_receipt_refs=["receipt-abc", "receipt-def"],
            note="10/10 tests")
        self.assertEqual(e.entry_type, ENTRY_VERDICT)
        v = self.led.latest_verdict("pr-3")
        self.assertEqual(v["verdict"], VERDICT_SUBSTANTIATED)
        self.assertEqual(v["evidence"], ["receipt-abc", "receipt-def"])

    def test_reject_requires_note(self):
        self.led.record_proposal("pr-4", "T", "H")
        with self.assertRaises(FrontierDirectorError) as ctx:
            self.led.update_verdict("pr-4", VERDICT_REJECTED)
        self.assertEqual(str(ctx.exception), "REJECTION_REQUIRES_NOTE")
        self.led.update_verdict("pr-4", VERDICT_REJECTED,
                                note="no measurable effect")
        self.assertEqual(self.led.latest_verdict("pr-4")["verdict"],
                         VERDICT_REJECTED)

    def test_unknown_proposal_and_invalid_verdict(self):
        with self.assertRaises(FrontierDirectorError) as ctx:
            self.led.update_verdict("ghost", VERDICT_REJECTED, note="n")
        self.assertEqual(str(ctx.exception), "UNKNOWN_PROPOSAL")
        self.led.record_proposal("pr-5", "T", "H")
        with self.assertRaises(FrontierDirectorError):
            self.led.update_verdict("pr-5", "MAYBE")
        with self.assertRaises(FrontierDirectorError) as ctx:
            self.led.update_verdict("pr-5", VERDICT_UNSUBSTANTIATED)
        self.assertEqual(str(ctx.exception), "VERDICT_UNCHANGED")

    def test_evidence_refs_must_be_nonempty_strings(self):
        self.led.record_proposal("pr-6", "T", "H")
        with self.assertRaises(FrontierDirectorError) as ctx:
            self.led.update_verdict("pr-6", VERDICT_SUBSTANTIATED,
                                    evidence_receipt_refs=[""])
        self.assertEqual(str(ctx.exception), "EVIDENCE_INVALID")
        with self.assertRaises(FrontierDirectorError) as ctx:
            self.led.update_verdict("pr-6", VERDICT_SUBSTANTIATED,
                                    evidence_receipt_refs=[42])
        self.assertEqual(str(ctx.exception), "EVIDENCE_INVALID")

    def test_verify_chain_detects_tamper(self):
        self.led.record_proposal("pr-7", "T", "H")
        self.led.update_verdict("pr-7", VERDICT_REJECTED, note="n1")
        self.led.update_verdict("pr-7", VERDICT_UNSUBSTANTIATED,
                                note="reopened")
        self.assertTrue(self.led.verify_chain()["valid"])
        import sqlite3
        c = sqlite3.connect(os.path.join(self.tmp, "fd.sqlite3"))
        c.execute("UPDATE fd_entries SET payload_json = "
                  "REPLACE(payload_json, 'reopened', 'tampered')")
        c.commit()
        c.close()
        v = self.led.verify_chain()
        self.assertFalse(v["valid"])
        self.assertEqual(v["broken_at"], 2)

    def test_verify_chain_detects_chain_break(self):
        import sqlite3
        self.led.record_proposal("pr-8", "T", "H")
        self.led.update_verdict("pr-8", VERDICT_REJECTED, note="n")
        db = os.path.join(self.tmp, "fd.sqlite3")
        c = sqlite3.connect(db)
        c.execute("DELETE FROM fd_entries WHERE seq = 1")
        c.commit()
        c.close()
        v = self.led.verify_chain()
        self.assertFalse(v["valid"])
        self.assertEqual(v["reason"], "CHAIN_BREAK")

    def test_queries_and_stats(self):
        self.led.record_proposal("pa", "T1", "H1")
        self.led.record_proposal("pb", "T2", "H2")
        self.led.record_proposal("pc", "T3", "H3")
        self.led.update_verdict("pa", VERDICT_SUBSTANTIATED,
                                evidence_receipt_refs=["r1"])
        self.led.update_verdict("pb", VERDICT_REJECTED, note="x")
        s = self.led.stats()
        self.assertEqual(s["proposals"], 3)
        self.assertEqual(s["substantiated"], 1)
        self.assertEqual(s["rejected"], 1)
        self.assertEqual(s["unsubstantiated"], 1)
        self.assertEqual(s["verdict_updates"], 2)
        self.assertEqual(len(self.led.proposals()), 3)
        self.assertEqual(len(self.led.verdicts("pa")), 1)

    def test_constructor_validation(self):
        with self.assertRaises(ValueError):
            ArchitectureResearchLedger("", self.signer)
        with self.assertRaises(ValueError):
            ArchitectureResearchLedger("  ", self.signer)
        with self.assertRaises(ValueError):
            ArchitectureResearchLedger(
                os.path.join(self.tmp, "x.db"), "not-a-signer")


class TestComparator(unittest.TestCase):
    def setUp(self):
        self.cmp = EvaluationComparator()

    def test_winner_declared(self):
        r = self.cmp.compare(
            {"label": "baseline", "output_digest": "d" * 64,
             "score": 0.70},
            {"label": "candidate", "output_digest": "e" * 64,
             "score": 0.85})
        self.assertEqual(r["winner"], "candidate")
        self.assertAlmostEqual(r["margin"], 0.15)
        self.assertFalse(r["tie"])

    def test_tie_reported_not_resolved(self):
        r = self.cmp.compare(
            {"label": "a", "output_digest": "d1", "score": 5},
            {"label": "b", "output_digest": "d2", "score": 5.0})
        self.assertIsNone(r["winner"])
        self.assertTrue(r["tie"])
        self.assertEqual(r["margin"], 0)

    def test_fail_closed_on_missing_parts(self):
        with self.assertRaises(FrontierDirectorError):
            self.cmp.compare({"label": "a", "score": 1},
                             {"label": "b", "output_digest": "d",
                              "score": 1})
        with self.assertRaises(FrontierDirectorError):
            self.cmp.compare(
                {"label": "a", "output_digest": "", "score": 1},
                {"label": "b", "output_digest": "d", "score": 1})
        with self.assertRaises(FrontierDirectorError):
            self.cmp.compare(
                {"label": "a", "output_digest": "d", "score": "x"},
                {"label": "b", "output_digest": "d2", "score": 1})
        with self.assertRaises(FrontierDirectorError):
            self.cmp.compare("nope", {"label": "b",
                                      "output_digest": "d",
                                      "score": 1})

    def test_labels_must_differ(self):
        with self.assertRaises(FrontierDirectorError) as ctx:
            self.cmp.compare(
                {"label": "same", "output_digest": "d1", "score": 1},
                {"label": "same", "output_digest": "d2", "score": 2})
        self.assertEqual(str(ctx.exception), "LABELS_MUST_DIFFER")


class _FakeChain:
    """Mimics GovernedProviderFallbackChain.complete() contract."""

    def __init__(self, outputs):
        self._outputs = list(outputs)
        self.calls = []

    def complete(self, *, subject_id, prompt):
        self.calls.append(prompt)
        out = self._outputs.pop(0) if self._outputs else None
        if out is None:
            return {"status": "ALL_PROVIDERS_FAILED", "attempts": []}
        return {"status": "EXECUTED", "provider_id": "prov-test",
                "attempt": 1, "output": out,
                "output_digest": "dg" * 32, "receipt": {},
                "attempts": []}


GOOD = ('```json\n{"proposals": ['
        '{"proposal_id": "rp-1", "title": "T1", '
        '"hypothesis": "H1", "rationale": "R1"}, '
        '{"proposal_id": "rp-2", "title": "T2", '
        '"hypothesis": "H2", "rationale": "R2"}]}')
BAD = "no json here at all"
CORRECTED = ('{"proposals": [{"proposal_id": "rp-1", "title": "T1", '
             '"hypothesis": "H1", "rationale": "R1"}]}')


class TestDiscovery(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="omnia92d-")
        self.signer = ReceiptSigner(b"g" * 32)
        self.led = ArchitectureResearchLedger(
            os.path.join(self.tmp, "fd.sqlite3"), self.signer)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_records_all_proposals_unsubstantiated(self):
        chain = _FakeChain([GOOD])
        st = ResearchDiscoveryStage(chain, self.led)
        r = st.discover("improve orchestration")
        self.assertEqual(r["status"], "RECORDED")
        self.assertEqual(len(r["recorded"]), 2)
        for rec in r["recorded"]:
            self.assertEqual(rec["verdict"], VERDICT_UNSUBSTANTIATED)
        self.assertEqual(self.led.stats()["proposals"], 2)
        props = self.led.proposals()
        self.assertEqual(props[0]["data"]["source"], "model:prov-test")
        self.assertEqual(props[0]["data"]["rationale"], "R1")

    def test_bounded_retry_with_feedback(self):
        chain = _FakeChain([BAD, CORRECTED])
        st = ResearchDiscoveryStage(chain, self.led)
        r = st.discover("g")
        self.assertEqual(r["status"], "RECORDED")
        self.assertEqual(len(chain.calls), 2)
        self.assertIn("rejected by the deterministic validator",
                      chain.calls[1])
        self.assertEqual(self.led.stats()["proposals"], 1)

    def test_all_providers_failed_fail_closed(self):
        chain = _FakeChain([])
        st = ResearchDiscoveryStage(chain, self.led)
        r = st.discover("g")
        self.assertEqual(r["status"], "FAILED")
        self.assertEqual(r["reason"], "ALL_PROVIDERS_FAILED")
        self.assertEqual(self.led.stats()["proposals"], 0)

    def test_validation_rejects_bad_batches(self):
        chain = _FakeChain([
            '{"proposals": []}',
            '{"proposals": [{"proposal_id": "", "title": "T", '
            '"hypothesis": "H"}]}',
            '{"proposals": [{"proposal_id": "rp-1", "title": "T", '
            '"hypothesis": "H"}, {"proposal_id": "rp-1", "title": "T", '
            '"hypothesis": "H"}]}',
            '{"proposals": [{"proposal_id": "rp-9", "title": "T", '
            '"hypothesis": "H"}] * 30}',
        ])
        st = ResearchDiscoveryStage(chain, self.led, max_attempts=4)
        r = st.discover("g")
        self.assertEqual(r["status"], "FAILED")
        self.assertIn("PARSE_FAILED", r["reason"])
        self.assertEqual(self.led.stats()["proposals"], 0)
        self.assertEqual(len(chain.calls), 4)

    def test_lessons_provider_feeds_prompt(self):
        chain = _FakeChain([CORRECTED])
        st = ResearchDiscoveryStage(
            chain, self.led,
            lessons_provider=lambda: ["lesson A", "lesson B"])
        st.discover("g")
        self.assertIn("- lesson A", chain.calls[0])
        self.assertIn("- lesson B", chain.calls[0])

    def test_broken_memory_does_not_crash_discovery(self):
        chain = _FakeChain([CORRECTED])
        def boom():
            raise RuntimeError("db gone")
        st = ResearchDiscoveryStage(chain, self.led,
                                    lessons_provider=boom)
        r = st.discover("g")
        self.assertEqual(r["status"], "RECORDED")
        self.assertIn("memory unavailable", chain.calls[0])

    def test_promotion_impossible_via_discovery(self):
        chain = _FakeChain([GOOD])
        st = ResearchDiscoveryStage(chain, self.led)
        st.discover("g")
        for p in self.led.proposals():
            self.assertNotEqual(p["data"]["verdict"],
                                VERDICT_SUBSTANTIATED)
            self.assertNotEqual(p["data"]["verdict"],
                                VERDICT_REJECTED)
            self.assertEqual(p["data"]["evidence"], [])

    def test_constructor_validation(self):
        with self.assertRaises(ValueError):
            ResearchDiscoveryStage("not-a-chain", self.led)
        with self.assertRaises(ValueError):
            ResearchDiscoveryStage(_FakeChain([]), "not-a-ledger")
        with self.assertRaises(ValueError):
            ResearchDiscoveryStage(_FakeChain([]), self.led,
                                   subject_id="")
        with self.assertRaises(ValueError):
            ResearchDiscoveryStage(_FakeChain([]), self.led,
                                   max_proposals=0)


if __name__ == "__main__":
    unittest.main()


from dataclasses import dataclass as _dc


@_dc(frozen=True)
class _StubPolicy:
    rule_id: str
    action_type: str
    verdict: str
    requires_human_approval: bool = False


class TestDispatch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="omnia92p-")
        self.signer = ReceiptSigner(b"h" * 32)
        self.led = ArchitectureResearchLedger(
            os.path.join(self.tmp, "fd.sqlite3"), self.signer)
        self.led.record_proposal("pr-x", "T", "H")
        self.led.update_verdict(
            "pr-x", VERDICT_SUBSTANTIATED,
            evidence_receipt_refs=["r-1"])

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_default_allowlist_simulated_only(self):
        pl = ComputeDispatchPlanner(self.led)
        plan = pl.plan_for("pr-x")
        self.assertEqual(len(plan["steps"]), 1)
        self.assertEqual(plan["steps"][0]["executor_kind"], "SIMULATED")
        self.assertFalse(plan["requires_human_approval"])
        self.assertEqual(plan["evidence"], ["r-1"])

    def test_unsubstantiated_never_gets_plan(self):
        self.led.record_proposal("pr-cold", "T2", "H2")
        pl = ComputeDispatchPlanner(self.led)
        with self.assertRaises(FrontierDirectorError) as ctx:
            pl.plan_for("pr-cold")
        self.assertEqual(str(ctx.exception), "NOT_SUBSTANTIATED")

    def test_non_simulated_requires_policy(self):
        pl = ComputeDispatchPlanner(
            self.led, allowed_kinds=("SIMULATED", "EVALUATION"))
        with self.assertRaises(FrontierDirectorError) as ctx:
            pl.plan_for("pr-x")
        self.assertEqual(str(ctx.exception),
                         "POLICY_GATE_REQUIRED:EVALUATION")

    def test_policy_must_be_review_with_human_approval(self):
        pl = ComputeDispatchPlanner(
            self.led, allowed_kinds=("SIMULATED", "EVALUATION"))
        bad = _StubPolicy("rule-1", "research.dispatch",
                          verdict="ALLOW",
                          requires_human_approval=False)
        with self.assertRaises(FrontierDirectorError) as ctx:
            pl.plan_for("pr-x", policy=bad)
        self.assertEqual(str(ctx.exception),
                         "POLICY_GATE_REQUIRED:EVALUATION")
        good = _StubPolicy("rule-2", "research.dispatch",
                           verdict="REVIEW",
                           requires_human_approval=True)
        plan = pl.plan_for("pr-x", policy=good)
        self.assertEqual([s["executor_kind"] for s in plan["steps"]],
                         ["SIMULATED", "EVALUATION"])
        self.assertTrue(plan["requires_human_approval"])
        self.assertEqual(plan["steps"][1]["depends_on"], ["s1"])

    def test_policy_malformed_refused(self):
        pl = ComputeDispatchPlanner(
            self.led, allowed_kinds=("SIMULATED", "EVIDENCE"))
        with self.assertRaises(FrontierDirectorError) as ctx:
            pl.plan_for("pr-x", policy="not-a-policy")
        self.assertEqual(str(ctx.exception), "POLICY_INVALID:EVIDENCE")

    def test_constructor_validation(self):
        with self.assertRaises(ValueError):
            ComputeDispatchPlanner("not-a-ledger")
        with self.assertRaises(ValueError):
            ComputeDispatchPlanner(self.led, allowed_kinds=())
        with self.assertRaises(ValueError):
            ComputeDispatchPlanner(self.led, allowed_kinds=("HTTP",))
        with self.assertRaises(ValueError):
            ComputeDispatchPlanner(self.led, max_steps=0)


class TestEndToEnd(unittest.TestCase):
    """The full directorate story: discover -> substantiate -> dispatch."""

    def test_full_pipeline(self):
        tmp = tempfile.mkdtemp(prefix="omnia92e2e-")
        try:
            signer = ReceiptSigner(b"e" * 32)
            led = ArchitectureResearchLedger(
                os.path.join(tmp, "fd.sqlite3"), signer)
            chain = _FakeChain([GOOD])
            st = ResearchDiscoveryStage(
                chain, led,
                lessons_provider=lambda: [
                    "llama-3.3-70b:free was delisted"])
            r = st.discover("governed orchestration")
            self.assertEqual(r["status"], "RECORDED")
            # a human (never the model) promotes rp-1 with real receipts
            led.update_verdict(
                "rp-1", VERDICT_SUBSTANTIATED,
                evidence_receipt_refs=["receipt-live-1"])
            pl = ComputeDispatchPlanner(
                led, allowed_kinds=("SIMULATED", "EVALUATION"))
            plan = pl.plan_for(
                "rp-1",
                policy=_StubPolicy("rule-9", "research.dispatch",
                                   verdict="REVIEW",
                                   requires_human_approval=True))
            self.assertEqual(
                [s["executor_kind"] for s in plan["steps"]],
                ["SIMULATED", "EVALUATION"])
            # rp-2 stays cold: no verdict, no plan, ever
            with self.assertRaises(FrontierDirectorError):
                pl.plan_for("rp-2")
            self.assertTrue(led.verify_chain()["valid"])
            self.assertEqual(led.stats()["substantiated"], 1)
            self.assertEqual(led.stats()["unsubstantiated"], 1)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
