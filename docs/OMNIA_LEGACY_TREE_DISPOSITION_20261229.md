# OMNIA Legacy Tree Disposition (Phase 94M - Phase 2)

Date: 2026-12-29. Snapshot anchor: repo state `8bc7920`
(`omnia-v0.6-95c-independent-node-keys`), BEFORE queue step 055's own changes.

## Decision (recorded, not merely proposed)

The legacy `jarvis/` tree (34 Python modules) is DEPRECATED as a
development surface but KEPT as-is, byte-for-byte, together with its 18
top-level test files (170 tests). The gradual merge of those tests into
the `omnia_dev_engine` suite is planned as queue step 056; nothing is
deleted in this step.

## OBSERVED evidence this decision is based on (reproducible at 8bc7920)

1. ZERO runtime coupling: no non-test file under `omnia_dev_engine/`,
   `tools/`, or `automation/` imports `jarvis.*` (grep-verified; count
   of importing files = 0). The legacy tree is reachable ONLY from its
   own tests - it is not on any production path.
2. Inventory (tools/test_inventory.py, at 8bc7920): 138 files / 946
   tests / 11 mock call sites total; jarvis-legacy namespace = 18 files
   / 170 tests / 1 mock call site (tests/test_evidence_evaluator_v1_1.py).
3. The 170 legacy tests currently pass as part of the suite; they are
   not failing, not skipped, not mocked out (1 mock call site total).

## What step 055 changes (and what it deliberately does NOT)

- DOES: prepend a 3-line DEPRECATED comment marker to each of the 18
  legacy test files; add this document. Purely additive comments - no
  behavior, no imports, no test-count change (verified by the in-script
  inventory gate: jarvis-legacy must remain 18 files / 170 tests and the
  total must remain 138 files / 946 tests).
- DOES NOT: touch the `jarvis/` modules themselves; delete or skip any
  test; change any namespace classification; decide the file-level merge
  order (that is step 056's scoping).

## Honesty boundary

"Deprecated" here means exactly: development and extension stop, the
marker and this document say so, and merge work is planned. It does NOT
mean the tests are invalid evidence today - they still exercise the
legacy tree for real at every suite run.

R2 stays open.
