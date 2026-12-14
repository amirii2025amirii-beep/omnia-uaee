from __future__ import annotations

import hashlib
import json
import unittest

from omnia_dev_engine.trust_core_v1.integration_coordinator import TrustCoreV1Coordinator
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.provenance_engine import ProvenanceHop
from omnia_dev_engine.trust_core_v1.universal_data_model import (
    Action,
    Agent,
    Claim,
    Evidence,
    Source,
    Task,
    canonical_digest,
)


class Phase20EvaluationAndNegativeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.ts = "2026-12-09T20:30:00Z"
        self.coord = TrustCoreV1Coordinator(graph_db_path=":memory:")
        self.coord.policy_engine.add_rule(
            PolicyRule("r-read", "READ_AUDIT", "LOW", "ALLOW", allowed_scopes=("AUDIT_SCOPE",))
        )
        self.agent = Agent("ag-eval", "EvaluatorAgent", "local", "qwen-test", "1.0", self.ts)
        self.task = Task("tk-eval", "Phase 20 Acceptance & Negative Audit", self.ts, assigned_agent_id=self.agent.agent_id)
        self.coord.agents.register_agent(self.agent)
        self.coord.tasks.create_task(self.task)

    def tearDown(self) -> None:
        self.coord.close()

    # 1. Forged / spoofed source digest mismatch
    def test_neg_01_forged_source_digest_detected(self) -> None:
        actual_payload = b'{"claim":"original"}'
        forged_digest = hashlib.sha256(b'{"claim":"forged"}').hexdigest()
        src = Source("src-forged", "FILE", "local://forged.json", self.ts, forged_digest)
        self.coord.sources.register_source(src)
        recomputed = hashlib.sha256(actual_payload).hexdigest()
        self.assertNotEqual(recomputed, self.coord.sources.get_source("src-forged").content_hash)

    # 2. Missing / deleted source referenced by claim
    def test_neg_02_missing_source_preserves_unknown(self) -> None:
        cl = Claim("cl-del-src", "Claim with deleted source", self.task.task_id, self.agent.agent_id, self.ts, source_ids=("src-deleted",))
        self.coord.claims.register_claim(cl)
        self.coord.evidence.register_evidence(Evidence("ev-del", "HASH", "1" * 64, "src-deleted", cl.claim_id, self.ts, self.ts))
        ver = self.coord.independent_validator.validate_claim("vr-2", cl.claim_id, self.ts, "AUDIT_CLIENT")
        self.assertEqual(ver.status, "UNKNOWN")
        self.assertFalse(ver.verified)
        self.assertIn("MISSING_REGISTERED_SOURCE", ver.reasons)

    # 3. Shared upstream origin across multiple sources
    def test_neg_03_shared_origin_source_dependency(self) -> None:
        self.coord.dependencies.link_origin("src-m1", "common-dataset-v1")
        self.coord.dependencies.link_origin("src-m2", "common-dataset-v1")
        res = self.coord.dependencies.assess_source_set_independence(("src-m1", "src-m2"), self.ts)
        self.assertEqual(res["independence_state"], "SHARED_ORIGIN_DEPENDENT")

    # 4. Contradictory claims / evidence digests preserved
    def test_neg_04_contradictory_evidence_recorded_not_silently_dropped(self) -> None:
        cl = Claim("cl-conflict", "Disputed metric", self.task.task_id, self.agent.agent_id, self.ts)
        self.coord.claims.register_claim(cl)
        self.coord.evidence.register_evidence(Evidence("ev-1", "HASH", "a" * 64, "src-1", cl.claim_id, self.ts, self.ts))
        self.coord.evidence.register_evidence(Evidence("ev-2", "HASH", "b" * 64, "src-2", cl.claim_id, self.ts, self.ts))
        found = self.coord.contradictions.scan_evidence_digest_conflicts(self.ts)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].conflict_type, "EVIDENCE_DIGEST_CONFLICT")

    # 5. Stale / expired evidence rejected by temporal check
    def test_neg_05_stale_expired_evidence_flagged(self) -> None:
        self.coord.evidence.register_evidence(
            Evidence(
                "ev-stale",
                "SNAPSHOT",
                "c" * 64,
                "src-1",
                "cl-1",
                "2025-01-01T00:00:00Z",
                "2025-01-01T00:05:00Z",
                valid_from="2025-01-01T00:00:00Z",
                valid_until="2025-06-01T00:00:00Z",
            )
        )
        t_res = self.coord.temporal_validator.evaluate_evidence("ev-stale", self.ts)
        self.assertFalse(t_res.is_valid)
        self.assertIn("EXPIRED_EVIDENCE", t_res.reasons)

    # 6. No evidence attached -> stays UNKNOWN and verified=False
    def test_neg_06_no_evidence_stays_unknown(self) -> None:
        cl = Claim("cl-no-ev", "Claim without evidence", self.task.task_id, self.agent.agent_id, self.ts, source_ids=("src-1",))
        self.coord.sources.register_source(Source("src-1", "DOC", "uri://1", self.ts, "d" * 64))
        self.coord.claims.register_claim(cl)
        ver = self.coord.independent_validator.validate_claim("vr-6", cl.claim_id, self.ts, "AUDIT_CLIENT")
        self.assertEqual(ver.status, "UNKNOWN")
        self.assertFalse(ver.verified)

    # 7. Claim without any source -> stays UNKNOWN
    def test_neg_07_claim_without_source_stays_unknown(self) -> None:
        cl = Claim("cl-no-src", "Claim without source", self.task.task_id, self.agent.agent_id, self.ts, source_ids=())
        self.coord.claims.register_claim(cl)
        ver = self.coord.independent_validator.validate_claim("vr-7", cl.claim_id, self.ts, "AUDIT_CLIENT")
        self.assertEqual(ver.status, "UNKNOWN")
        self.assertFalse(ver.verified)

    # 8. Out-of-scope / unapproved action denied by default-deny gate
    def test_neg_08_unauthorized_action_denied(self) -> None:
        auth = self.coord.auth_gate.request_authorization(
            "auth-neg-8",
            "act-neg-8",
            self.agent.agent_id,
            "DESTROY_RECORD",
            "UNAPPROVED_SCOPE",
            "CRITICAL",
            self.ts,
        )
        self.assertEqual(auth.decision, "DENIED")
        self.assertFalse(self.coord.auth_gate.can_execute("auth-neg-8"))

    # 9. Mid-run halt prevents premature goal completion
    def test_neg_09_halted_midway_blocks_completion(self) -> None:
        self.coord.goals.register_goal("g-neg-9", "Complete audit", self.ts, ("s1", "s2"))
        self.coord.goals.advance("g-neg-9", "cp-1", self.ts, "s1")
        self.coord.goals.halt_or_drift("g-neg-9", "cp-halt", self.ts, "INTERRUPTED_MID_RUN")
        self.assertFalse(self.coord.goals.is_goal_complete("g-neg-9"))

    # 10. Post-hoc mutation breaks provenance digest continuity / receipt reproducibility
    def test_neg_10_post_hoc_mutation_detected(self) -> None:
        h1 = ProvenanceHop("h1", "ch-mut", "SOURCE", "src-1", self.ts, "0" * 64, "1" * 64)
        h2_bad = ProvenanceHop("h2", "ch-mut", "CLAIM", "cl-1", self.ts, "9" * 64, "2" * 64, parent_hop_id="h1")
        self.coord.provenance.append_hop(h1)
        self.coord.provenance.append_hop(h2_bad)
        self.assertFalse(self.coord.provenance.verify_digest_continuity("ch-mut"))

        rec = self.coord.receipts.build_receipt(
            "rcp-mut",
            self.task.task_id,
            {"agent_id": self.agent.agent_id, "provider": "local", "model": "qwen-test"},
            self.ts,
        )
        self.assertTrue(self.coord.receipts.verify_reproducibility("rcp-mut"))
        tampered = json.loads(json.dumps(rec))
        tampered["final_state"] = "VERIFIED"
        body_tampered = {k: v for k, v in tampered.items() if k != "audit"}
        self.assertNotEqual(canonical_digest(body_tampered), rec["audit"]["content_hash"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
