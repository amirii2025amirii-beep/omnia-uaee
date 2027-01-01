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
