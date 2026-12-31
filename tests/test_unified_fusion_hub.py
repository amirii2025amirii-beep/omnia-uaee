import unittest

from omnia_dev_engine.integration.intelligence_pipeline import run_pipeline
from omnia_dev_engine.integration.unified_fusion_hub import UnifiedFusionHub


class TestUnifiedFusionHubAndPipeline(unittest.TestCase):
    def setUp(self):
        self.hub = UnifiedFusionHub()
        self.hub.register(
            name="test.pipeline",
            handler=run_pipeline,
            source="omnia_dev_engine.integration.intelligence_pipeline",
            domain="unified_intelligence",
        )
        self.hub.connect("omnia.unified_intelligence", ("test.pipeline",))
        self.payload = {
            "claim": "Offline smoke test claim",
            "evidence_items": [
                {
                    "evidence_id": "E1",
                    "source": "local_unit_test",
                    "excerpt": "Deterministic mock evidence",
                    "relation": "supports",
                    "independence_group": "grp-1",
                }
            ],
            "messages": [{"role": "user", "content": "ping"}],
            "targets": [{"provider": "mock", "model": "mock-1", "allow_live": True}],
            "task_type": "general",
        }

    def test_unknown_chain_denied(self):
        res = self.hub.execute(
            "does.not.exist",
            self.payload,
            approved=True,
            attested=True,
            policy_gate=lambda _: True,
        )
        self.assertEqual(res.status, "DENIED")
        self.assertIn("Unknown chain", res.reason)

    def test_hold_without_attestation_or_approval(self):
        res_no_attest = self.hub.execute(
            "omnia.unified_intelligence",
            self.payload,
            approved=True,
            attested=False,
            policy_gate=lambda _: True,
        )
        self.assertEqual(res_no_attest.status, "DENIED")
        self.assertIn("HOLD", res_no_attest.reason)

        res_no_approval = self.hub.execute(
            "omnia.unified_intelligence",
            self.payload,
            approved=False,
            attested=True,
            policy_gate=lambda _: True,
        )
        self.assertEqual(res_no_approval.status, "DENIED")
        self.assertIn("HOLD", res_no_approval.reason)

        res_no_gate = self.hub.execute(
            "omnia.unified_intelligence",
            self.payload,
            approved=True,
            attested=True,
            policy_gate=None,
        )
        self.assertEqual(res_no_gate.status, "DENIED")
        self.assertIn("HOLD", res_no_gate.reason)

    def test_policy_gate_denies_capability(self):
        res = self.hub.execute(
            "omnia.unified_intelligence",
            self.payload,
            approved=True,
            attested=True,
            policy_gate=lambda _: False,
        )
        self.assertEqual(res.status, "DENIED")
        self.assertIn("policy denied", res.reason.lower())

    def test_blocked_sources_rejected(self):
        for blocked in ("trust_core_v1", "uaee_vault_isolated"):
            with self.assertRaises(PermissionError):
                self.hub.register(
                    name=f"bad.{blocked}",
                    handler=lambda x: x,
                    source=f"omnia_dev_engine/{blocked}/mod",
                    domain="forbidden",
                )

    def test_pipeline_executes_fail_closed_and_fuses(self):
        res = self.hub.execute(
            "omnia.unified_intelligence",
            self.payload,
            approved=True,
            attested=True,
            policy_gate=lambda _: True,
        )
        self.assertEqual(res.status, "COMPLETED", msg=res.reason)
        self.assertEqual(
            res.output.stages,
            ("MULTI_MODEL_EXECUTION", "EVIDENCE_ASSESSMENT", "INTELLIGENCE_FUSION"),
        )
        self.assertEqual(res.output.fused_result.status, "COMPLETED")
        self.assertEqual(res.output.fused_result.claims[0].evidence_ids, ("E1",))
        self.assertEqual(
            res.output.fused_result.claims[0].verification_status,
            "NOT_INDEPENDENTLY_VERIFIED",
        )
        self.assertEqual(res.output.fused_result.claims[0].status, "UNKNOWN")


    def test_process_preexecuted_happy_path(self):
        from types import SimpleNamespace
        from omnia_dev_engine.integration.intelligence_pipeline import (
            UnifiedIntelligencePipeline,
        )

        pipe = UnifiedIntelligencePipeline()
        runs = (
            SimpleNamespace(status="SUCCESS", provider="mock", model="m1", text="ok-1", mocked=True),
            SimpleNamespace(status="FAILED", provider="mock", model="m2", text=None, mocked=None),
        )
        model_result = SimpleNamespace(runs=runs)
        outputs = pipe._to_fusion_outputs(
            claim="Preexecuted claim",
            claim_id="C1",
            model_result=model_result,
            evidence_result=SimpleNamespace(evidence_ids=("E1",)),
        )
        res = pipe.process_preexecuted(
            claim="Preexecuted claim",
            evidence_items=self.payload["evidence_items"],
            model_outputs=outputs,
            model_result=model_result,
        )
        self.assertEqual(res.stages[0], "PREEXECUTED_MODEL_RESULTS")
        self.assertEqual(res.fused_result.status, "COMPLETED")
        self.assertEqual(res.fused_result.model_count, 1)

    def test_process_preexecuted_rejects_duplicate_and_empty_runs(self):
        from types import SimpleNamespace
        from omnia_dev_engine.integration.intelligence_pipeline import (
            UnifiedIntelligencePipeline,
        )

        pipe = UnifiedIntelligencePipeline()
        dup_runs = SimpleNamespace(
            runs=(
                SimpleNamespace(status="SUCCESS", provider="mock", model="m1", text="a", mocked=True),
                SimpleNamespace(status="SUCCESS", provider="mock", model="m1", text="b", mocked=True),
            )
        )
        with self.assertRaises(ValueError):
            pipe._to_fusion_outputs(
                claim="Dup test",
                claim_id="C1",
                model_result=dup_runs,
                evidence_result=SimpleNamespace(evidence_ids=()),
            )

        empty_runs = SimpleNamespace(
            runs=(SimpleNamespace(status="FAILED", provider="mock", model="m1", text=None, mocked=None),)
        )
        with self.assertRaises(RuntimeError):
            pipe._to_fusion_outputs(
                claim="Empty test",
                claim_id="C1",
                model_result=empty_runs,
                evidence_result=SimpleNamespace(evidence_ids=()),
            )


if __name__ == "__main__":
    unittest.main()
