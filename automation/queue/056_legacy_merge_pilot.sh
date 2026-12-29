#!/usr/bin/env bash
# 056 (self-contained): Phase 94M Phase 3 - legacy merge PLAN + PILOT.
# TWO gated artifacts, both NEW files (no OLD state exists):
#   docs/OMNIA_LEGACY_MERGE_PLAN_20261229.md - evidence-based merge plan:
#     Bucket A (5 legacy files / 80 tests have omnia equivalents, APIs
#     divergent - port = re-express intent, never copy; order ascending);
#     Bucket B (13 files / 90 tests, NO equivalent - legacy coverage kept
#     until the capability itself is ported or dropped with evidence);
#     6 untested legacy modules - deletion deliberately left open.
#   tests/test_action_registry_omnia_merge.py - PILOT port (8 tests):
#     legacy test_action_registry_v1.py intent re-expressed against the
#     omnia ActionRegistry contract; semantic gaps (in-memory only, no
#     update_metadata, no terminal-transition guard) pinned as an
#     explicit failing-if-regressed contract, NOT silent omissions.
#     Legacy file stays in place - nothing deleted.
# Post-apply invariant gate: totals must read 139 files / 954 tests /
# 11 mock call sites.
# Checksum-gated (both), fail-closed, idempotent, partial-state guard
# like 042-055. Constants embedded (94N-fix).
T="tests/test_action_registry_omnia_merge.py"
D="docs/OMNIA_LEGACY_MERGE_PLAN_20261229.md"
T_SHA="2ad82dbda26810c9ae9ecb4eadc542def0aae8a1b3a8198aa1a3d263eeb3f8a8"
D_SHA="9f24dab48fb3fc167918a001c7dce44a3c4111eaed172e5c17cb331656ade9b5"
if [ -f "$T" ] && [ -f "$D" ] && echo "$T_SHA  $T" | sha256sum -c - >/dev/null 2>&1 && echo "$D_SHA  $D" | sha256sum -c - >/dev/null 2>&1; then echo "056_ALREADY_PRESENT"; exit 0; fi
if [ -f "$T" ] || [ -f "$D" ]; then echo "056_PARTIAL_STATE_FAIL_STOP"; exit 1; fi
cat > "$T.new" <<'P56TST'
"""Queue step 056: Phase 94M Phase 3 - legacy merge pilot (action registry).

First GRADUAL MERGE of a jarvis-legacy test file into the omnia_dev_engine
suite, per docs/OMNIA_LEGACY_MERGE_PLAN_20261229.md. The legacy file
tests/test_action_registry_v1.py stays in place (disposition: nothing is
deleted until the port is proven). This file re-expresses the legacy test
intent against the omnia API, and pins the semantic gaps that have NO
omnia equivalent (SQLite persistence, update_metadata, legacy transition
state machine) as an explicit, failing-if-regressed contract - recorded
evidence, not silent omission.
"""
from __future__ import annotations

import unittest

from omnia_dev_engine.trust_core_v1.action_registry import ActionRegistry
from omnia_dev_engine.trust_core_v1.universal_data_model import Action

TS = "2026-12-29T00:00:00+00:00"


def _action(action_id="action-001", task_id="task-001", **kw):
    values = dict(
        action_id=action_id,
        task_id=task_id,
        agent_id="agent-001",
        action_type="workspace.read",
        created_at=TS,
    )
    values.update(kw)
    return Action(**values)


class ActionRegistryOmniaMergeTests(unittest.TestCase):
    """Legacy test_action_registry_v1.py intent, re-expressed for omnia."""

    def setUp(self):
        self.registry = ActionRegistry()

    def test_registration_seeds_history_with_initial_state(self):
        action = self.registry.register_action(_action())
        self.assertEqual(action.execution_status, "NOT_EXECUTED")
        history = self.registry.history("action-001")
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0].execution_status, "NOT_EXECUTED")
        self.assertEqual(history[0].note, "ACTION_RECORDED")

    def test_duplicate_registration_rejected(self):
        self.registry.register_action(_action())
        with self.assertRaises(ValueError):
            self.registry.register_action(_action())

    def test_retrieval_returns_registered_fields(self):
        self.registry.register_action(_action())
        action = self.registry.get_action("action-001")
        self.assertEqual(action.task_id, "task-001")
        self.assertEqual(action.agent_id, "agent-001")
        self.assertEqual(action.action_type, "workspace.read")

    def test_task_filter_via_by_task(self):
        self.registry.register_action(_action("action-001", task_id="task-001"))
        self.registry.register_action(_action("action-002", task_id="task-002"))
        self.assertEqual(len(self.registry.by_task("task-001")), 1)
        self.assertEqual(
            self.registry.by_task("task-001")[0].action_id, "action-001"
        )

    def test_valid_transition_updates_state_and_history(self):
        self.registry.register_action(_action())
        updated = self.registry.record_transition(
            "action-001", TS, "IN_FLIGHT", authorization_id="auth-1"
        )
        self.assertEqual(updated.execution_status, "IN_FLIGHT")
        self.assertEqual(updated.authorization_id, "auth-1")
        self.assertIn("last_transition_at", updated.metadata)
        history = self.registry.history("action-001")
        self.assertEqual(
            [r.execution_status for r in history],
            ["NOT_EXECUTED", "IN_FLIGHT"],
        )

    def test_invalid_status_rejected_everywhere(self):
        with self.assertRaises(ValueError):
            self.registry.register_action(
                _action(execution_status="AUTHORIZED")
            )
        self.registry.register_action(_action())
        with self.assertRaises(ValueError):
            self.registry.record_transition("action-001", TS, "SUCCEEDED")

    def test_unknown_action_rejected(self):
        with self.assertRaises(KeyError):
            self.registry.get_action("missing")
        with self.assertRaises(KeyError):
            self.registry.record_transition("missing", TS, "IN_FLIGHT")
        with self.assertRaises(KeyError):
            self.registry.history("missing")

    def test_semantic_gaps_are_explicit_not_silent(self):
        # Honest boundary: legacy-only behaviors with NO omnia equivalent
        # (SQLite persistence, update_metadata, terminal-transition guard)
        # are pinned here as a failing-if-regressed contract. The omnia
        # registry must stay in-memory and rule-free UNTIL the merge plan
        # decides otherwise - these assertions record today's gap, they
        # do not celebrate it.
        self.assertFalse(hasattr(self.registry, "update_metadata"))
        self.registry.register_action(_action())
        # the legacy guard would reject SUCCEEDED -> RUNNING; omnia (today) does not
        self.registry.record_transition("action-001", TS, "COMPLETED")
        back = self.registry.record_transition("action-001", TS, "IN_FLIGHT")
        self.assertEqual(back.execution_status, "IN_FLIGHT")


if __name__ == "__main__":
    unittest.main(verbosity=2)
P56TST
echo "$T_SHA  $T.new" | sha256sum -c - >/dev/null 2>&1 || { echo "056_TEST_CHECKSUM_FAIL_NO_MV"; rm -f "$T.new" "$D.new"; exit 1; }
cat > "$D.new" <<'P56DOC'
# OMNIA Legacy Merge Plan (Phase 94M - Phase 3)

Date: 2026-12-29. Snapshot anchor: repo state `bcf8763`
(`omnia-v0.6-94m-legacy-disposition`), BEFORE queue step 056's own files.

Evidence base: `tools/test_inventory.py` at bcf8763 (138 files / 946
tests / 11 mocks; jarvis-legacy = 18 files / 170 tests / 1 mock) plus
direct method-level reading of both module trees. Nothing below is
estimated; everything was read from the code.

## API divergence (OBSERVED, method level)

Same class names, divergent contracts. Example - action registry:
legacy `jarvis.trust.action_registry_v1.ActionRegistry` is SQLite-backed
(persistence across instances), raises dedicated errors
(`DuplicateActionError` / `ActionNotFoundError` / `InvalidActionTransition`),
exposes `list_actions` / `update_metadata` / `get_history`, and enforces a
transition state machine (terminal states cannot restart; vocabulary
NOT_STARTED / RUNNING / SUCCEEDED). omnia
`omnia_dev_engine.trust_core_v1.action_registry.ActionRegistry` is
in-memory, raises `ValueError` / `KeyError`, exposes `register_action` /
`record_transition` / `get_action` / `history` / `by_task` with vocabulary
NOT_EXECUTED / PREPARED / IN_FLIGHT / COMPLETED / FAILED, and enforces NO
transition rules. Therefore "port a test" means re-expressing the test
INTENT against the omnia contract - never copying it.

## Bucket A - omnia equivalent exists; port test-by-test (5 files / 80 tests)

| legacy file | tests | omnia target | status |
|---|---:|---|---|
| tests/test_action_registry_v1.py | 16 | trust_core_v1/action_registry.py | PILOT ported in 056 (8 tests) |
| tests/test_task_registry_v1.py | 14 | trust_core_v1/task_registry.py | pending |
| tests/test_agent_identity_registry_v1.py | 15 | trust_core_v1/agent_identity.py | pending |
| tests/test_claim_engine_v1.py | 17 | trust_core_v1/claim_engine.py | pending |
| tests/test_source_registry_v1.py | 18 | trust_core_v1/source_registry.py | pending |

Merge order: ascending legacy size, one file per queue step, legacy file
KEPT in place until its port covers the mapped intent (disposition rule:
nothing deleted until the port is proven).

## Bucket B - NO omnia equivalent yet (13 files / 90 tests)

Kept as legacy coverage; the underlying jarvis capability must be ported
(or consciously dropped with evidence) BEFORE its tests can merge:

test_trust_entity_schemas (16), test_intelligence_fusion (11),
test_evidence_engine (9), test_universal_records (8),
test_multi_model_engine (8), test_evidence_evaluator_v1_1 (8, 1 mock),
test_cognitive_orchestrator (8), test_intelligence_router (7),
test_execution_engine (6), test_agents (3), test_policy_tools (3),
test_states (2), test_store_orchestrator (1).

## Untested legacy modules (6 files, 0 tests) - deletion deliberately open

jarvis/agents/runtime.py, jarvis/cli.py, jarvis/models/gateway.py,
jarvis/security/policy.py, jarvis/trust/evidence_evaluator_v1.py,
jarvis/trust/evidence_registry_v1.py. No test exercises them; deletion is
a separate, evidence-gated decision NOT taken here.

## Pilot record (step 056)

tests/test_action_registry_omnia_merge.py - 8 tests: registration seeds
history; duplicate rejected (ValueError); field retrieval; by_task filter;
valid transition updates state + history + metadata; invalid status
rejected at construction AND transition; unknown action rejected
(KeyError, three surfaces). Explicit gap contract
(`test_semantic_gaps_are_explicit_not_silent`): omnia registry must stay
in-memory, without update_metadata, without a terminal-transition guard -
pinned so any silent behavior change fails loudly.

## Expected post-056 totals

139 files / 954 tests / 11 mock call sites (the in-script inventory gate
enforces exactly this).

R2 stays open.
P56DOC
echo "$D_SHA  $D.new" | sha256sum -c - >/dev/null 2>&1 || { echo "056_DOC_CHECKSUM_FAIL_NO_MV"; rm -f "$T.new" "$D.new"; exit 1; }
mv "$T.new" "$T"
mv "$D.new" "$D"
python tools/test_inventory.py | python3 -c "
import json, sys
d = json.load(sys.stdin)
t = d['totals']
cur = [e for e in d['entries'] if e['namespace'] == 'current']
ok = (t['files'] == 139 and t['tests'] == 954 and t['mock_call_sites'] == 11
      and any(e['path'].endswith('test_action_registry_omnia_merge.py') for e in cur))
if not ok:
    print('056_INVARIANT_FAIL: total=%d/%d/%d' % (t['files'], t['tests'], t['mock_call_sites']))
    sys.exit(1)
print('056_INVARIANT_OK: 139/954/11; pilot file counted in current namespace')
" || { echo "056_INVARIANT_GATE_FAIL"; exit 1; }
python -m pytest -q "$T" 2>/dev/null | tail -1 | grep -q "8 passed" || { echo "056_PILOT_RUN_FAIL"; exit 1; }
echo "056_TESTS_OK"
echo "056_DOC_OK"
echo "056_APPLIED"
