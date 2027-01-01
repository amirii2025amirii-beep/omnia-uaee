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
| tests/test_task_registry_v1.py | 14 | trust_core_v1/task_registry.py | PORTED in 059 (14 tests) |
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

## Pilot record (step 059)

tests/test_task_registry_omnia_merge.py - 14 tests re-express the legacy
task-registry intent against `trust_core_v1/task_registry.py`: registration
and initial checkpoint history; duplicate rejection (ValueError); field
retrieval; hierarchy listing through subtasks; assignment transition;
checkpoint metadata/history; invalid status rejection; unknown-task
rejection (KeyError); and explicit gap contracts. The omnia registry is
in-memory, has no list_tasks/state filter, no update_task/objective update,
no legacy RECEIVED/PLANNED/AUTHORIZED/UNKNOWN state machine, no SQLite
persistence, and no metadata type validation. These gaps are recorded as
current behavior, not as equivalent legacy semantics or a security claim.
The legacy test file and module remain unchanged.

## Expected post-056 totals

139 files / 954 tests / 11 mock call sites (the in-script inventory gate
enforces exactly this).

## Expected post-059 totals

150 files / 997 tests / 11 mock call sites. The step-059 inventory gate
enforces exactly this total and verifies that the port file is in the
current namespace with 14 tests and zero mock call sites.

R2 stays open.
