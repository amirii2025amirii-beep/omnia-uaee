import json
import os
import sqlite3
import tempfile
import unittest

from omnia_dev_engine.trust_core_v1.federation_envelope import (
    FederationExporter,
    FederationImporter,
)
from omnia_dev_engine.trust_core_v1.governance_proxy import GovernanceProxy
from omnia_dev_engine.trust_core_v1.independent_attestator import (
    IndependentAttestator,
)
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner
from omnia_dev_engine.trust_core_v1.self_evolution import (
    SelfEvolutionCycle,
    verify_snapshot,
)
from omnia_dev_engine.trust_core_v1.self_evolution_runner import (
    SelfEvolutionRunner,
)


def _configure(rt):
    rt.add_rule(PolicyRule(
        rule_id="ALLOW-PLAN-STEP-SIMULATED",
        action_type="PLAN_STEP",
        risk_level="LOW",
        verdict="ALLOW",
        allowed_scopes=("plan-execution",),
        requires_human_approval=False,
    ))
    rt.register_executor("SIMULATED", lambda args: {
        "status": "SIMULATED_NO_LIVE_EXEC",
        "description": str(args.get("description", "")),
    })


class TestFederationSelfEvolution(unittest.TestCase):
    """Node A completes a governed self-evolution cycle and ships the
    evidence (execution receipts + signed transition snapshot) to node B
    inside a Phase 81 FederationEnvelope.  Node B independently re-verifies
    everything — envelope seal, receipt chain, transition chain — and
    cross-binds the imported receipts to the transition digests."""

    def setUp(self):
        self.key = b"f" * 32
        self.signer = ReceiptSigner(self.key)
        self.paths = []
        self.proxy = None

    def tearDown(self):
        if self.proxy is not None:
            self.proxy.close()
        for p in self.paths:
            if os.path.exists(p):
                os.unlink(p)

    def _tmp_db(self, name):
        fd, path = tempfile.mkstemp(suffix=f".{name}.sqlite3")
        os.close(fd)
        os.unlink(path)
        self.paths.append(path)
        for suffix in ("-wal", "-shm"):
            self.paths.append(path + suffix)
        return path

    def _run_cycle(self):
        db_a = self._tmp_db("nodeA")
        self.proxy = GovernanceProxy(db_a, _configure, signing_key=self.key)

        def execute(_prev):
            rec = self.proxy.execute(
                execution_id="fed-001-s1", subject_id="self-evolution",
                action_type="PLAN_STEP", scope="plan-execution",
                risk_level="LOW", executor_kind="SIMULATED",
                arguments={"description": "governed step"},
            )
            return {"executed": [{"execution_id": rec.execution_id,
                                  "status": rec.status,
                                  "receipt_hash": rec.receipt_hash}]}

        handlers = {
            "DISCOVER": lambda _p: {"signals": ["drift:coverage"]},
            "PROPOSE": lambda _p: {"proposal": "probe", "risk": "LOW"},
            "GOVERNED_PLAN": lambda _p: {"plan_id": "fed-001",
                                         "steps": [{"step_id": "s1"}]},
            "EXECUTE": execute,
            "EVALUATE": lambda _p: {"verdict": "PASS"},
            "POST_DEPLOYMENT_AUDIT": lambda _p: {"audit": "independent"},
        }
        cycle = SelfEvolutionCycle(cycle_id="fed-cyc", signer=self.signer,
                                   code_version="v0.5",
                                   approval_gate=lambda _r: "APPROVED")
        attestator = IndependentAttestator(db_a, self.signer)
        res = SelfEvolutionRunner(cycle=cycle, handlers=handlers,
                                  attestator=attestator,
                                  approval_ref="FED-HR-1").run()
        self.assertEqual(res["status"], "COMPLETED", res)
        self.assertEqual(res["transition_count"], 7)
        return db_a, cycle

    def _envelope(self, db_a, cycle):
        exporter = FederationExporter(
            db_a, self.signer, sender_id="node-a",
            policy_rules=[{
                "carrier": "self_evolution_transition_snapshot",
                "cycle_id": "fed-cyc",
                "snapshot": cycle.snapshot(),
            }])
        envelope = exporter.export()
        return json.loads(json.dumps(envelope))  # transport round-trip

    def test_full_cycle_export_import_independent_verify(self):
        db_a, cycle = self._run_cycle()
        envelope = self._envelope(db_a, cycle)
        db_b = self._tmp_db("nodeB_peer")
        importer = FederationImporter(self.signer, peer_db_path=db_b)
        verdict = importer.import_envelope(envelope)
        self.assertEqual(verdict["status"], "ACCEPTED", verdict)
        self.assertEqual(verdict["receipt_count"], 1)
        self.assertTrue(verdict["peer_attestation"]["attested"])
        # independent re-derivation of the transition chain at node B
        carrier = envelope["policy_rules"][0]
        self.assertEqual(carrier["carrier"],
                         "self_evolution_transition_snapshot")
        v = verify_snapshot(carrier["snapshot"], self.signer)
        self.assertTrue(v["chain_valid"])
        self.assertTrue(v["signatures_valid"])
        self.assertEqual(v["transition_count"], 7)

    def test_imported_receipts_bind_to_transition_chain(self):
        db_a, cycle = self._run_cycle()
        envelope = self._envelope(db_a, cycle)
        db_b = self._tmp_db("nodeB_peer")
        verdict = FederationImporter(self.signer,
                                     peer_db_path=db_b).import_envelope(
                                         envelope)
        self.assertEqual(verdict["status"], "ACCEPTED")
        conn = sqlite3.connect(db_b)
        conn.row_factory = sqlite3.Row
        peer_rows = [dict(r) for r in conn.execute(
            "SELECT * FROM receipts ORDER BY id")]
        conn.close()
        self.assertEqual(len(peer_rows), 1)
        # CROSS-BINDING: rebuild the EXECUTE stage artifact from the peer
        # ledger and recompute its canonical digest — it must equal the
        # output_digest bound into the SIGNED EXECUTE transition receipt.
        snap = envelope["policy_rules"][0]["snapshot"]
        exec_rec = [r for r in snap["receipts"]
                    if r["to_stage"] == "EXECUTE"][-1]
        rebuilt_artifact = {"executed": [{
            "execution_id": peer_rows[0]["execution_id"],
            "status": peer_rows[0]["status"],
            "receipt_hash": peer_rows[0]["receipt_hash"],
        }]}
        from omnia_dev_engine.trust_core_v1.universal_data_model import (
            canonical_digest,
        )
        self.assertEqual(canonical_digest(rebuilt_artifact),
                         exec_rec["output_digest"])

    def test_tampered_envelope_rejected(self):
        db_a, cycle = self._run_cycle()
        envelope = self._envelope(db_a, cycle)
        envelope["receipt_rows"][0]["signature"] = \
            "ff" + envelope["receipt_rows"][0]["signature"][2:]
        # NOTE: the envelope seal covers the receipt rows too, so tampering a
        # row breaks the OUTER seal first — checked before row re-verification.
        verdict = FederationImporter(self.signer).import_envelope(envelope)
        self.assertEqual(verdict["status"], "REJECTED")
        self.assertIn("ENVELOPE_SIGNATURE_INVALID", verdict["reasons"])

    def test_tampered_transition_snapshot_detected(self):
        db_a, cycle = self._run_cycle()
        envelope = self._envelope(db_a, cycle)
        snap = envelope["policy_rules"][0]["snapshot"]
        snap["receipts"][3]["approval_ref"] = "FORGED-HR"
        v = verify_snapshot(snap, self.signer)
        self.assertFalse(v["chain_valid"])

    def test_export_blocked_when_source_ledger_unattested(self):
        db_a, _cycle = self._run_cycle()
        conn = sqlite3.connect(db_a)
        conn.execute("UPDATE receipts SET signature=replace(signature, "
                     "substr(signature,1,2), 'ff')")
        conn.commit()
        conn.close()
        exporter = FederationExporter(db_a, self.signer, sender_id="node-a")
        with self.assertRaises(ValueError) as ctx:
            exporter.export()
        self.assertIn("EXPORT_BLOCKED_SOURCE_NOT_ATTESTED", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
