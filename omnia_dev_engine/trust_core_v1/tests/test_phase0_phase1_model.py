from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from omnia_dev_engine.trust_core_v1.phase0_baseline import collect_baseline
from omnia_dev_engine.trust_core_v1.universal_data_model import (
    Action,
    Agent,
    AuditEvent,
    Authorization,
    Claim,
    Dependency,
    Evidence,
    EvidenceReceipt,
    Execution,
    Model,
    Source,
    Task,
    Verification,
)


class Phase0AndPhase1ModelTests(unittest.TestCase):
    def test_phase0_baseline_collects_state_without_mutating_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            fake_repo = tmp_path / "repo"
            (fake_repo / "omnia_dev_engine" / "v3_4_generated").mkdir(parents=True)
            (fake_repo / "omnia_dev_engine" / "v3_4_tests").mkdir(parents=True)
            (fake_repo / "omnia_dev_engine" / "v3_4_generated" / "mod.py").write_text("X=1\n", encoding="utf-8")
            (fake_repo / "omnia_dev_engine" / "v3_4_tests" / "test_mod.py").write_text("pass\n", encoding="utf-8")

            snap = collect_baseline(fake_repo, home_dir=tmp_path)
            self.assertFalse(snap["verified"])
            self.assertFalse(snap["implementation_complete"])
            self.assertEqual(snap["v3_4_generated_files"], ["omnia_dev_engine/v3_4_generated/mod.py"])
            self.assertEqual(snap["v3_4_test_files"], ["omnia_dev_engine/v3_4_tests/test_mod.py"])

    def test_universal_entities_default_to_unknown_and_unverified(self) -> None:
        ts = "2026-12-09T18:00:00Z"
        agent = Agent("ag-1", "auditor", "openai", "gpt-test", "1.0", ts)
        model = Model("md-1", "openai", "gpt-test", "1.0", ts)
        task = Task("tk-1", "Inspect provenance", ts, assigned_agent_id=agent.agent_id)
        action = Action("ac-1", task.task_id, agent.agent_id, "READ_EVIDENCE", ts)
        source = Source("src-1", "FILE", "local://doc", ts, "a" * 64)
        claim = Claim("cl-1", "Sample claim", task.task_id, agent.agent_id, ts, source_ids=(source.source_id,))
        ev = Evidence("ev-1", "HASH_RECORD", "b" * 64, source.source_id, claim.claim_id, ts, ts)
        dep = Dependency("dp-1", source.source_id, claim.claim_id, "DERIVED_FROM", ts)
        auth = Authorization("au-1", action.action_id, agent.agent_id, ts)
        ver = Verification("vr-1", claim.claim_id, "EXT_VERIFIER_01", ts)
        exe = Execution("ex-1", action.action_id, task.task_id, ts)
        evt = AuditEvent("evt-1", "CLAIM_CREATED", claim.claim_id, ts, payload={"model_id": model.model_id})
        rcp = EvidenceReceipt(
            "rcp-1",
            task.task_id,
            agent.agent_id,
            ts,
            claim_ids=(claim.claim_id,),
            source_ids=(source.source_id,),
            evidence_ids=(ev.evidence_id,),
            dependency_ids=(dep.dependency_id,),
            action_ids=(action.action_id,),
            authorization_status=auth.decision,
            execution_status=exe.status,
            validation_status=ver.status,
        )

        self.assertEqual(claim.status, "UNKNOWN")
        self.assertEqual(ev.verification_status, "UNKNOWN")
        self.assertEqual(dep.independence_state, "UNKNOWN")
        self.assertEqual(auth.decision, "NOT_AUTHORIZED")
        self.assertFalse(ver.verified)
        self.assertEqual(exe.status, "NOT_EXECUTED")
        self.assertEqual(len(evt.event_hash), 64)
        self.assertFalse(rcp.independently_verified)
        self.assertEqual(rcp.final_state, "UNKNOWN")
        self.assertEqual(len(rcp.content_hash), 64)

    def test_self_verification_with_verified_true_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            Verification(
                verification_id="vr-bad",
                target_id="cl-1",
                verifier_id="BUILDER_ENGINE_V3_4",
                evaluated_at="2026-12-09T18:00:00Z",
                status="VERIFIED",
                verified=True,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
