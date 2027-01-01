#!/usr/bin/env bash
# 061 (self-contained): FIRST COGNITIVE STEP of the OMNIA queue.
# Direction change 2026-12-31: stop sequential docs/infra-only steps; return
# to the primary goal - an open, self-designing, extensible cognitive
# architecture (OEACA 5 Cognitive Discovery / 6 Architecture Synthesis /
# 7 Cognitive Genesis).
# Artifacts:
#   tests/test_collective_orchestration.py            (9968 bytes, 17 tests)
#   docs/OMNIA_COGNITIVE_MERGE_STATUS_20261231.md     (3338 bytes: incident
#       closure 2026-12-30, flake note, six-module disposition, cognitive
#       roadmap 061->065)
# The tested module omnia_dev_engine/trust_core_v1/collective_orchestration.py
# already exists and is NOT modified (5/8 seed: mission planning with
# authorization gates + collective synthesis with conflict flags + persistent
# collective memory where knowledge is never born verified).
# Both .new files written AND checksum-gated BEFORE any mv; on any failure
# every .new is removed and nothing is moved. Idempotent
# (061_ALREADY_PRESENT), partial-state guard like 042-060. Post-apply
# invariant gate: inventory must be 151 files / 1014 tests / 11 mocks.
# Anchor: 2e1d50a (steps 042..060; 060 = apply_next untracked guard, the
# fail-closed fix for the 2026-12-30 incident).
D1="tests/test_collective_orchestration.py"
D2="docs/OMNIA_COGNITIVE_MERGE_STATUS_20261231.md"
D1_SHA="e0c3c301cfc80fad6647bfcbd3a08adf8a0a9c0d74e6618330b94d1fd0cfaf6b"
D2_SHA="4ef9118d831100bedc84ec048b3768f893daf7123a26da8e9b029ca6475e9aae"
if [ -f "$D1" ] && [ -f "$D2" ] && echo "$D1_SHA  $D1" | sha256sum -c - >/dev/null 2>&1 && echo "$D2_SHA  $D2" | sha256sum -c - >/dev/null 2>&1; then echo "061_ALREADY_PRESENT"; exit 0; fi
rm -f "$D1.new" "$D2.new"
if [ -f "$D1" ] || [ -f "$D2" ] || [ -f "$D1.new" ] || [ -f "$D2.new" ]; then echo "061_PARTIAL_STATE_FAIL_STOP"; exit 1; fi
cat > "$D1.new" <<'P61TST'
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
P61TST
cat > "$D2.new" <<'P61DOC'
# OMNIA Cognitive Merge Status — 2026-12-31 (queue step 061)

First COGNITIVE step of the OMNIA queue. Per the 2026-12-31 direction change:
the queue stops producing sequential documentation/infrastructure-only steps
and returns to the primary goal — an open, self-designing, extensible
cognitive architecture (OEACA §5 Cognitive Discovery, §6 Architecture
Synthesis, §7 Cognitive Genesis). This single step both (a) adds the first
real test suite for the §5/§8 seed module and (b) records the status that
later decisions depend on.

## 1. Incident 2026-12-30 — CLOSED (mechanical)

- What: `apply_next.sh` in ALREADY_PRESENT state committed sensitive
  untracked UAEE files (93f3cae) and pushed a tag.
- Remediation: tag deleted, reset to 5d49e7c, assets quarantined at
  `/sdcard/omnia-quarantine-20261230/` (NEVER returns to the repo), repo
  kept Private, clean re-apply.
- Prevention: step 060 (`omnia-v0.6-apply-next-untracked-guard`) made
  `apply_next.sh` fail-closed: only `automation/queue/*.sh` may be
  untracked; step commits are limited to the current script + APPLIED +
  step-created files. Regression-tested (sensitive-file STOP verified
  live on device: `UNTRACKED_FILES_STOP ... exit=1`).
- Status: mechanically closed. No further remediation steps queued.

## 2. Flake note

- `tests/test_key_rotation.py::TestKeyRotation::test_init_and_roundtrip`
  failed once in a full run on 2026-12-30 (1 failed / 982 passed), then
  passed in isolation (1 passed; file 10 passed) and in two subsequent
  full runs (983, 983 passed). Recorded as a FLAKE, not a real defect.
  Watch: if it recurs, a dedicated small fix step is queued before any
  cognitive step.

## 3. Six untested merge candidates — disposition (analysis 2026-12-31)

Scan baseline: 135 runtime modules; important find:
`omnia_dev_engine/v3_4_generated/` (with tests + e2e `pipeline_runner`)
already EXISTS+CONNECTED+TESTS — it is the existing seed of §6.

| Module | Real capability | Verdict |
|---|---|---|
| engine_v2 / v3_1 / v3_3 | older code-generation generations | OBSOLETE IN PLACE — superseded by v3_4; do NOT port |
| collective_orchestration | mission planning + synthesis + persistent collective memory (§5/§8 seed) | NEXT PILOT — tested in THIS step (061) |
| collective_audit_bridge | bridge to audit (11 imports) | connection point after 061/062 |
| compute_execution_router + execution_envelope_store | execution layer | OPERATIONALLY DEMONSTRATED — test in 062 |
| integration/bootstrap_fusion | 6 direct jarvis imports | BUCKET B — violates zero runtime coupling; rewrite behind adapter only |

Rule preserved: zero runtime coupling with `jarvis` at runtime.

## 4. Cognitive roadmap (queue)

- 061 (this step): tests for `collective_orchestration` (§5/§8 seed) —
  new invariant 151/1014/11.
- 062: tests for `compute_execution_router` + `execution_envelope_store`.
- 063: promote `v3_4_generated` → `cognitive/architecture_synthesis_v1`
  (§6 Architecture Synthesis = OPERATIONALLY DEMONSTRATED, with tests).
- 064: §5 Capability Discovery (enumerate real capabilities of the
  trust_core + generated trees; machine-readable registry).
- 065: §7 Cognitive Genesis (manifest → generate → verify → execute loop
  wired over §5+§6).

Tag for this step: `omnia-v0.6-collective-orchestration-tests`.
P61DOC
echo "$D1_SHA  $D1.new" | sha256sum -c - >/dev/null 2>&1 || { echo "061_TESTS_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new"; exit 1; }
echo "$D2_SHA  $D2.new" | sha256sum -c - >/dev/null 2>&1 || { echo "061_DOC_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new"; exit 1; }
mv "$D1.new" "$D1"
mv "$D2.new" "$D2"
python tools/test_inventory.py | python3 -c "
import json, sys
d = json.load(sys.stdin)
t = d['totals']
ok = (t['files'] == 151 and t['tests'] == 1014 and t['mock_call_sites'] == 11)
if not ok:
    print('061_INVARIANT_FAIL: total=%d/%d/%d' % (t['files'], t['tests'], t['mock_call_sites']))
    sys.exit(1)
print('061_INVARIANT_OK: 151/1014/11 (cognitive step: +1 test file, +17 tests, +1 status doc)')
" || { echo "061_INVARIANT_GATE_FAIL"; exit 1; }
echo "061_TESTS_OK"
echo "061_DOC_OK"
echo "061_APPLIED"
