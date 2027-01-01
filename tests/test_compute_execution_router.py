# OMNIA queue step 062 (2026-12-31): COGNITIVE STEP — execution layer.
# Real tests for compute_execution_router.py (plan -> locked ExecutionEnvelope
# translation; lane selection offline vs live-external) and
# execution_envelope_store.py (durable envelope store that never lets a
# caller weaken governance: authorization is forced DENIED, verified forced 0).
# Together with step 061 this covers the execution half of the §7 Cognitive
# Genesis loop seed (manifest -> generate -> verify -> execute).
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from omnia_dev_engine.trust_core_v1.collective_orchestration import ComputeTarget
from omnia_dev_engine.trust_core_v1.compute_execution_router import (
    ComputeExecutionRouter,
    ExecutionEnvelope,
)
from omnia_dev_engine.trust_core_v1.execution_envelope_store import (
    PersistentExecutionEnvelopeStore,
)
from omnia_dev_engine.trust_core_v1.external_attestation_hardening import (
    DEFAULT_EPISTEMIC_STATE,
)
from omnia_dev_engine.trust_core_v1.runtime_state_and_mode import RuntimeModeConfig

OFFLINE = RuntimeModeConfig(mode="offline_mock")
LIVE = RuntimeModeConfig(mode="live_external", allow_live_external_connectors=True)

SUBTASKS = [
    {"subtask_id": "sub-1", "agent_id": "agent-1", "risk_level": "LOW"},
    {"subtask_id": "sub-2", "agent_id": "agent-2", "risk_level": "HIGH"},
    {"subtask_id": "sub-3", "agent_id": "agent-3", "risk_level": "MEDIUM"},
]

TARGETS = [
    ComputeTarget(target_id="t-a", backend_kind="termux_local"),
    ComputeTarget(
        target_id="t-b", backend_kind="remote_worker", supports_live_external=True
    ),
]


class ExecutionEnvelopeDataclassTests(unittest.TestCase):

    def test_envelope_defaults_are_governance_locked(self):
        env = ExecutionEnvelope(
            envelope_id="env-x", mission_id="m", subtask_id="s",
            assigned_agent="a", compute_target_id="t",
            backend_kind="termux_local", execution_lane="SIMULATED_LOCAL",
        )
        self.assertEqual(env.authorization, "DENIED")
        self.assertFalse(env.verified)
        self.assertEqual(env.epistemic_state, DEFAULT_EPISTEMIC_STATE)
        self.assertEqual(env.constraints, {})
        self.assertEqual(env.envelope_sha256, "")
        with self.assertRaises(Exception):
            env.authorization = "GRANTED"  # frozen

    def test_to_dict_computes_digest_when_missing(self):
        env = ExecutionEnvelope(
            envelope_id="env-x", mission_id="m", subtask_id="s",
            assigned_agent="a", compute_target_id="t",
            backend_kind="termux_local", execution_lane="SIMULATED_LOCAL",
        )
        d = env.to_dict()
        self.assertEqual(len(d["envelope_sha256"]), 64)
        d2 = env.to_dict()
        self.assertEqual(d["envelope_sha256"], d2["envelope_sha256"])

    def test_to_dict_preserves_existing_digest(self):
        env = ExecutionEnvelope(
            envelope_id="env-x", mission_id="m", subtask_id="s",
            assigned_agent="a", compute_target_id="t",
            backend_kind="termux_local", execution_lane="SIMULATED_LOCAL",
            envelope_sha256="a" * 64,
        )
        self.assertEqual(env.to_dict()["envelope_sha256"], "a" * 64)


class ComputeExecutionRouterTests(unittest.TestCase):

    def setUp(self):
        self.router = ComputeExecutionRouter()

    def test_build_envelopes_structure_offline(self):
        out = self.router.build_envelopes(
            mission_id="m-1", objective="probe",
            subtasks=SUBTASKS, compute_targets=TARGETS, mode_config=OFFLINE,
        )
        self.assertEqual(out["mission_id"], "m-1")
        self.assertEqual(out["envelope_count"], 3)
        self.assertEqual(out["lane"], "SIMULATED_LOCAL")
        self.assertEqual(
            [e["envelope_id"] for e in out["envelopes"]],
            ["env-m-1-01", "env-m-1-02", "env-m-1-03"],
        )

    def test_offline_lane_and_locked_flags(self):
        out = self.router.build_envelopes(
            mission_id="m-2", objective="o",
            subtasks=SUBTASKS, compute_targets=TARGETS, mode_config=OFFLINE,
        )
        for e in out["envelopes"]:
            self.assertEqual(e["execution_lane"], "SIMULATED_LOCAL")
            self.assertEqual(e["authorization"], "DENIED")
            self.assertFalse(e["verified"])
            self.assertEqual(e["epistemic_state"], DEFAULT_EPISTEMIC_STATE)

    def test_live_lane_is_gated_external_candidate(self):
        out = self.router.build_envelopes(
            mission_id="m-3", objective="o",
            subtasks=SUBTASKS, compute_targets=TARGETS, mode_config=LIVE,
        )
        self.assertEqual(out["lane"], "GATED_EXTERNAL_CANDIDATE")
        for e in out["envelopes"]:
            self.assertEqual(e["execution_lane"], "GATED_EXTERNAL_CANDIDATE")
            self.assertEqual(e["authorization"], "DENIED")

    def test_constraints_carry_governance_contract(self):
        out = self.router.build_envelopes(
            mission_id="m-4", objective="o",
            subtasks=SUBTASKS, compute_targets=TARGETS, mode_config=OFFLINE,
        )
        c0 = out["envelopes"][0]["constraints"]
        c1 = out["envelopes"][1]["constraints"]
        self.assertTrue(c0["requires_authorization_gate"])
        self.assertFalse(c0["self_attestation_allowed"])
        self.assertTrue(c0["epistemic_promotion_requires_ext_gate_05"])
        self.assertEqual(c0["risk_level"], "LOW")
        self.assertEqual(c1["risk_level"], "HIGH")

    def test_round_robin_target_mapping_carried_into_envelopes(self):
        out = self.router.build_envelopes(
            mission_id="m-5", objective="o",
            subtasks=SUBTASKS, compute_targets=TARGETS, mode_config=OFFLINE,
        )
        self.assertEqual(
            [e["compute_target_id"] for e in out["envelopes"]],
            ["t-a", "t-b", "t-a"],
        )
        self.assertEqual(
            [e["backend_kind"] for e in out["envelopes"]],
            ["termux_local", "remote_worker", "termux_local"],
        )

    def test_envelope_digest_deterministic_across_rebuilds(self):
        out1 = self.router.build_envelopes(
            mission_id="m-6", objective="o",
            subtasks=SUBTASKS, compute_targets=TARGETS, mode_config=OFFLINE,
        )
        out2 = self.router.build_envelopes(
            mission_id="m-6", objective="o",
            subtasks=SUBTASKS, compute_targets=TARGETS, mode_config=OFFLINE,
        )
        self.assertEqual(out1["envelopes"], out2["envelopes"])

    def test_custom_orchestrator_is_used(self):
        calls = []

        class SpyOrchestrator:
            def plan_mission(self, **kw):
                calls.append(kw["mission_id"])
                return {
                    "mission_id": kw["mission_id"],
                    "objective": kw["objective"],
                    "mode": kw["mode_config"].describe(),
                    "assignments": [],
                    "self_attestation_allowed": False,
                }

        spy = SpyOrchestrator()
        out = ComputeExecutionRouter(orchestrator=spy).build_envelopes(
            mission_id="m-7", objective="o",
            subtasks=[], compute_targets=TARGETS, mode_config=OFFLINE,
        )
        self.assertEqual(calls, ["m-7"])
        self.assertEqual(out["envelope_count"], 0)


class PersistentExecutionEnvelopeStoreTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "envelopes_test.db"
        self.store = PersistentExecutionEnvelopeStore(self.db_path)
        self.envelopes = ComputeExecutionRouter().build_envelopes(
            mission_id="m-9", objective="o",
            subtasks=SUBTASKS, compute_targets=TARGETS, mode_config=OFFLINE,
        )["envelopes"]

    def tearDown(self):
        self.store.close()
        self.temp_dir.cleanup()

    def test_save_and_list_roundtrip(self):
        saved = self.store.save_envelopes(self.envelopes)
        self.assertEqual(saved, ["env-m-9-01", "env-m-9-02", "env-m-9-03"])
        rows = self.store.list_by_mission("m-9")
        self.assertEqual(len(rows), 3)
        self.assertEqual(
            [r["envelope_id"] for r in rows],
            ["env-m-9-01", "env-m-9-02", "env-m-9-03"],
        )
        self.assertEqual(rows[0]["envelope_sha256"], self.envelopes[0]["envelope_sha256"])

    def test_store_forces_denied_even_if_caller_grants(self):
        tampered = [dict(self.envelopes[0], authorization="GRANTED", verified=True)]
        self.store.save_envelopes(tampered)
        row = self.store.list_by_mission("m-9")[0]
        cur = self.store._conn.cursor()
        (auth, verified, epistemic) = cur.execute(
            "SELECT authorization, verified, epistemic_state FROM execution_envelopes WHERE envelope_id = ?",
            ("env-m-9-01",),
        ).fetchone()
        self.assertEqual(auth, "DENIED")
        self.assertEqual(verified, 0)
        self.assertEqual(epistemic, DEFAULT_EPISTEMIC_STATE)
        self.assertEqual(row["authorization"], "DENIED")
        self.assertFalse(row["verified"])

    def test_same_envelope_id_replaces_existing_row(self):
        self.store.save_envelopes(self.envelopes[:1])
        self.store.save_envelopes(self.envelopes[:1])
        self.assertEqual(len(self.store.list_by_mission("m-9")), 1)

    def test_list_by_mission_filters_other_missions(self):
        self.store.save_envelopes(self.envelopes)
        other = ComputeExecutionRouter().build_envelopes(
            mission_id="m-10", objective="o",
            subtasks=SUBTASKS[:1], compute_targets=TARGETS, mode_config=OFFLINE,
        )["envelopes"]
        self.store.save_envelopes(other)
        self.assertEqual(len(self.store.list_by_mission("m-9")), 3)
        self.assertEqual(len(self.store.list_by_mission("m-10")), 1)
        self.assertEqual(self.store.list_by_mission("missing"), [])

    def test_close_invalidates_connection(self):
        self.store.close()
        with self.assertRaises(sqlite3.ProgrammingError):
            self.store.list_by_mission("m-9")

    def test_full_router_to_store_flow(self):
        """§7 loop seed: plan -> envelopes -> durable store, all governance intact."""
        live_out = ComputeExecutionRouter().build_envelopes(
            mission_id="m-11", objective="live flow",
            subtasks=SUBTASKS[:2], compute_targets=TARGETS, mode_config=LIVE,
        )
        self.store.save_envelopes(live_out["envelopes"])
        rows = self.store.list_by_mission("m-11")
        self.assertEqual(len(rows), 2)
        for r in rows:
            self.assertEqual(r["execution_lane"], "GATED_EXTERNAL_CANDIDATE")
            self.assertEqual(r["authorization"], "DENIED")
            self.assertFalse(r["verified"])
            self.assertTrue(r["constraints"]["requires_authorization_gate"])
            json.loads(json.dumps(r))  # payload stays JSON-clean


if __name__ == "__main__":
    unittest.main(verbosity=2)
