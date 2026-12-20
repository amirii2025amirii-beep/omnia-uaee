# OMNIA Technical Debt Register — Phase 82

Scope: non-functional debt audited at Phase 82. Each item records status
and the SAFE action taken (power = explicit policy + approval + auditable
receipts; nothing is ever deleted blindly).

## 1. Rogue `tests` package in site-packages (IDENTIFIED — LEFT IN PLACE)

- Path: `$PREFIX/lib/python3.13/site-packages/tests/`
- Contents: a bitcoin-wallet test suite (`bip38_protected_key_tests.json`,
  `electrum_keys.json`, `mnemonics_tests.json`, `block*.pickle`) shipped
  by some pip-installed package; importing it also tries optional
  `mysql`/`mariadb`/`psycopg` dependencies and prints import errors.
- Risk: it SHADOWS the repo's `tests/` for dotted imports (`import tests`,
  `python3 -m unittest tests.something`).
- Immunity: `scripts/run_omnia_tests.sh` (and all manual verification in
  this project) uses `python3 -m unittest discover -s tests -p "<mod>.py"`
  — discovery is path-based, so the rogue package is never imported.
- Decision: DO NOT delete (not ours). If the owning pip package is ever
  identified and no longer needed, the USER may `python3 -m pip uninstall
  <pkg>` on their own judgement.
- Standing device rule: NEVER invoke device tests by dotted module name.

## 2. Default receipt signing key (AUDIT PASS — NO CHANGE)

- `$HOME/.omnia/receipt_signing.key`: 32 bytes, mode 600, parent dir 700.
- `OMNIA_SIGNING_KEY` is NOT set in `$HOME/.omnia_env`; every runtime/demo
  uses the auto-created file key. Accepted as the fail-safe default.
- Model API keys (e.g. `OMNIA_OPENROUTER_KEY`) remain env-only, stored in
  `$HOME/.omnia_env` (mode 600), OUTSIDE the repository. Verified.

## 3. task_registry.py vs governed_task_registry.py (LEGACY — KEPT)

- `task_registry.py` (4675B) + `tests/test_task_registry.py`: legacy
  plain registry; still tracked and green.
- `governed_task_registry.py` (11616B) + `tests/test_task_registry_v1.py`:
  the governed path — PRIMARY.
- Decision: both kept (removal would break green tests). New components
  MUST use the governed variant.

## 4. ResourceWarnings (OPEN — diagnostic recorded here)

- Full runner is green at Phase 82. A dev-mode diagnostic remains open:
  `python3 -X dev -m unittest discover -s tests -p "test_governance_proxy.py"`
  (repeat per module as needed). Findings, if any, get their own fix phase.

## 5. GovernanceProxy promotion + demo migration (DONE — Phases 82/84)

- The canonical reusable class now lives in
  `omnia_dev_engine/trust_core_v1/governance_proxy.py` (verbatim extraction
  from `scripts/parallel_live_demo_openrouter.py`, 6 tests).
- Phase 84: migration COMPLETE — the demo now imports the shared module;
  the local class was removed (2682B). Behavior verified identical: full
  test runner green, and a live demo run with both parts EXECUTED and
  MAIN/MODEL audits CHAIN_VALID + SIGNATURES_VALID.
