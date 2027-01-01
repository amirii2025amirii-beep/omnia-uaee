# OMNIA queue step 061 (2026-12-31): FIRST COGNITIVE STEP.
# Real tests for omnia_dev_engine/trust_core_v1/collective_orchestration.py —
# the §5/§8 seed (multi-agent orchestration + collective synthesis + shared memory).
# Governance invariants under test: authorization gate always required,
# self-attestation never allowed, knowledge never born verified.
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from omnia_dev_engine.trust_core_v1.collective_orchestration import (
    ComputeTarget,
    CollectiveIntelligenceSynthesizer,
    PersistentCollectiveMemory,
    UniversalIntelligenceOrchestrator,
)
from omnia_dev_engine.trust_core_v1.external_attestation_hardening import (
    DEFAULT_EPISTEMIC_STATE,
)
from omnia_dev_engine.trust_core_v1.runtime_state_and_mode import RuntimeModeConfig

OFFLINE = RuntimeModeConfig(mode="offline_mock")
LIVE = RuntimeModeConfig(mode="live_external", allow_live_external_connectors=True)


def local_target(target_id="t-local", **kw):
    return ComputeTarget(target_id=target_id, backend_kind="termux_local", **kw)


def remote_target(target_id="t-remote", **kw):
    return ComputeTarget(
        target_id=target_id, backend_kind="remote_worker",
        max_concurrency=2, supports_live_external=True, **kw
    )


class OrchestratorPlanMissionTests(unittest.TestCase):

    def setUp(self):
        self.orch = UniversalIntelligenceOrchestrator()

    def _subtasks(self, n):
        return [
            {"subtask_id": f"sub-{i+1}", "agent_id": f"agent-{i+1}", "risk_level": "LOW"}
            for i in range(n)
        ]

    def test_compute_target_frozen_with_defaults(self):
        t = ComputeTarget(target_id="x", backend_kind="termux_local")
        self.assertEqual(t.max_concurrency, 1)
        self.assertFalse(t.supports_live_external)
        with self.assertRaises(Exception):
            t.target_id = "y"  # frozen dataclass must reject mutation

    def test_plan_mission_structure_and_governance_gates(self):
        plan = self.orch.plan_mission(
            mission_id="m-1", objective="probe reality",
            subtasks=self._subtasks(2), compute_targets=[local_target()],
            mode_config=OFFLINE,
        )
        self.assertEqual(plan["mission_id"], "m-1")
        self.assertEqual(plan["objective"], "probe reality")
        self.assertFalse(plan["self_attestation_allowed"])
        self.assertEqual(len(plan["assignments"]), 2)
        for a in plan["assignments"]:
            self.assertTrue(a["requires_authorization_gate"])
            self.assertEqual(a["risk_level"], "LOW")

    def test_plan_mission_round_robin_distribution(self):
        plan = self.orch.plan_mission(
            mission_id="m-2", objective="fan-out",
            subtasks=self._subtasks(4),
            compute_targets=[local_target("t-a"), local_target("t-b")],
            mode_config=OFFLINE,
        )
        got = [a["compute_target"] for a in plan["assignments"]]
        self.assertEqual(got, ["t-a", "t-b", "t-a", "t-b"])

    def test_plan_mission_offline_mode_accepts_all_targets(self):
        plan = self.orch.plan_mission(
            mission_id="m-3", objective="offline sweep",
            subtasks=self._subtasks(2),
            compute_targets=[local_target(), remote_target()],
            mode_config=OFFLINE,
        )
        self.assertFalse(plan["mode"]["live_external_active"])
        backends = {a["backend_kind"] for a in plan["assignments"]}
        self.assertEqual(backends, {"termux_local", "remote_worker"})

    def test_plan_mission_live_mode_filters_ineligible_targets(self):
        plan = self.orch.plan_mission(
            mission_id="m-4", objective="live sweep",
            subtasks=self._subtasks(2),
            compute_targets=[local_target(), remote_target()],
            mode_config=LIVE,
        )
        self.assertTrue(plan["mode"]["live_external_active"])
        for a in plan["assignments"]:
            self.assertEqual(a["backend_kind"], "remote_worker")

    def test_plan_mission_live_mode_without_capable_targets_falls_back_local(self):
        plan = self.orch.plan_mission(
            mission_id="m-5", objective="degraded live",
            subtasks=self._subtasks(1),
            compute_targets=[local_target()],
            mode_config=LIVE,
        )
        self.assertEqual(plan["assignments"][0]["compute_target"], "fallback-local")
        self.assertEqual(plan["assignments"][0]["backend_kind"], "termux_local")

    def test_plan_mission_default_ids_and_risk_for_sparse_subtasks(self):
        plan = self.orch.plan_mission(
            mission_id="m-6", objective="sparse",
            subtasks=[{}, {}], compute_targets=[local_target()],
            mode_config=OFFLINE,
        )
        self.assertEqual(plan["assignments"][0]["subtask_id"], "m-6-sub-1")
        self.assertEqual(plan["assignments"][1]["assigned_agent"], "agent-2")
        self.assertEqual(plan["assignments"][0]["risk_level"], "MEDIUM")


class CollectiveSynthesizerTests(unittest.TestCase):

    def setUp(self):
        self.syn = CollectiveIntelligenceSynthesizer()

    def test_synthesize_consensus_single_assertion(self):
        out = self.syn.synthesize(
            topic="gravity",
            contributions=[
                {"agent_id": "a1", "assertion": "g pulls down"},
                {"agent_id": "a2", "assertion": "g pulls down"},
            ],
        )
        self.assertFalse(out["conflict_detected"])
        self.assertEqual(out["candidate_claim"], "g pulls down")
        self.assertEqual(out["supporters"]["g pulls down"], ["a1", "a2"])

    def test_synthesize_conflict_majority_wins_but_flag_set(self):
        out = self.syn.synthesize(
            topic="origin",
            contributions=[
                {"agent_id": "a1", "assertion": "claim-X"},
                {"agent_id": "a2", "assertion": "claim-X"},
                {"agent_id": "a3", "assertion": "claim-Y"},
            ],
        )
        self.assertTrue(out["conflict_detected"])
        self.assertEqual(out["candidate_claim"], "claim-X")

    def test_synthesize_shared_origin_warnings_sorted_and_unique(self):
        out = self.syn.synthesize(
            topic="news",
            contributions=[
                {"agent_id": "a1", "assertion": "s1", "origin_id": "src-9"},
                {"agent_id": "a2", "assertion": "s1", "origin_id": "src-9"},
                {"agent_id": "a3", "assertion": "s1"},
            ],
            shared_origin_ids={"src-9"},
        )
        self.assertEqual(
            out["origin_warnings"],
            ["SHARED_ORIGIN_DEPENDENT:a1:src-9", "SHARED_ORIGIN_DEPENDENT:a2:src-9"],
        )

    def test_synthesize_digest_deterministic_and_never_verified(self):
        args = dict(
            topic="t",
            contributions=[{"agent_id": "a1", "assertion": "x"}],
        )
        out1 = self.syn.synthesize(**args)
        out2 = self.syn.synthesize(**args)
        self.assertEqual(out1["knowledge_digest"], out2["knowledge_digest"])
        self.assertEqual(len(out1["knowledge_digest"]), 64)
        self.assertFalse(out1["verified"])
        self.assertEqual(out1["epistemic_state"], DEFAULT_EPISTEMIC_STATE)

    def test_synthesize_empty_contributions_is_neutral(self):
        out = self.syn.synthesize(topic="void", contributions=[])
        self.assertEqual(out["candidate_claim"], "")
        self.assertFalse(out["conflict_detected"])


class PersistentCollectiveMemoryTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "collective_test.db"
        self.memory = PersistentCollectiveMemory(self.db_path)
        self.entry = CollectiveIntelligenceSynthesizer().synthesize(
            topic="fusion",
            contributions=[{"agent_id": "a1", "assertion": "c1"}],
        )

    def tearDown(self):
        self.memory.close()
        self.temp_dir.cleanup()

    def test_store_and_list_roundtrip_preserves_payload(self):
        digest = self.memory.store_knowledge(self.entry)
        self.assertEqual(digest, self.entry["knowledge_digest"])
        rows = self.memory.list_by_topic("fusion")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["candidate_claim"], "c1")
        self.assertEqual(json.loads(json.dumps(rows[0])), self.entry)

    def test_stored_knowledge_is_always_unverified(self):
        self.entry["verified"] = True  # even a caller claiming verification...
        self.memory.store_knowledge(self.entry)
        row = self.memory.list_by_topic("fusion")[0]
        cur = self.memory._conn.cursor()
        (verified_flag,) = cur.execute(
            "SELECT verified FROM collective_knowledge WHERE knowledge_digest = ?",
            (self.entry["knowledge_digest"],),
        ).fetchone()
        self.assertEqual(verified_flag, 0)  # ...storage records it unverified.

    def test_same_digest_replaces_existing_row(self):
        d1 = self.memory.store_knowledge(self.entry)
        d2 = self.memory.store_knowledge(self.entry)
        self.assertEqual(d1, d2)
        self.assertEqual(len(self.memory.list_by_topic("fusion")), 1)

    def test_list_by_topic_filters_other_topics(self):
        self.memory.store_knowledge(self.entry)
        other = CollectiveIntelligenceSynthesizer().synthesize(
            topic="elsewhere", contributions=[{"agent_id": "a2", "assertion": "c2"}],
        )
        self.memory.store_knowledge(other)
        self.assertEqual(len(self.memory.list_by_topic("fusion")), 1)
        self.assertEqual(len(self.memory.list_by_topic("elsewhere")), 1)
        self.assertEqual(self.memory.list_by_topic("missing"), [])

    def test_close_invalidates_connection(self):
        self.memory.close()
        with self.assertRaises(sqlite3.ProgrammingError):
            self.memory.list_by_topic("fusion")


if __name__ == "__main__":
    unittest.main(verbosity=2)
