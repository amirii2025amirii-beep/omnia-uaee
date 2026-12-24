# Magentic (Microsoft Agent Framework) ↔ OMNIA — Architecture Comparison

Scope note: registered in-repo per the Phase 92 "all options" decision.
Sources: public Magentic-One / Microsoft Agent Framework material on the
two-ledger orchestration pattern. OMNIA side: this repository, Phase 92
(Frontier R&D Directorate) and Phase 93 (governed Progress Ledger).

## 1. The two-ledger pattern, side by side

| Concern | Magentic | OMNIA hybrid (Phase 93) |
|---|---|---|
| Outer loop state | Task Ledger: facts, plan, team | Task snapshot enters the ledger as a 64-hex `task_digest` at `begin_cycle` |
| Inner loop state | Progress Ledger: current state, next speaker, instruction, is_complete | `ProgressLedger` entries: CYCLE_START / STEP / REPLAN / CYCLE_COMPLETE |
| Ledger storage | In-memory scratchpad, discarded with the run | SQLite, append-only, hash-chained, HMAC-signed (`ReceiptSigner`) |
| Tamper evidence | None (process memory) | `verify_chain()` → HASH_MISMATCH / CHAIN_BREAK / SIGNATURE_INVALID with `broken_at` index |
| Re-plan trigger | Orchestrator decides each loop; unbounded in principle | First-class `request_replan` event with a hard budget (`max_replans_per_cycle`, default 3); on exhaustion → `REPLAN_BUDGET_EXHAUSTED`, fail-closed |
| Loop runaway | Mitigated by prompts/limits | Impossible by construction: budget is enforced in the write path, not by convention |
| Who may close a task | Model-led (`is_complete`) | Only a governance action (`complete_cycle`); automated actors may only append STEP/REPLAN |
| Promotion of ideas to action | Implicit | Impossible from discovery (Phase 92): every proposal is born UNSUBSTANTIATED; human-only promotion with evidence receipt refs |
| Non-deterministic actor trust | Prompted team | GovernedProviderFallbackChain + PolicyEngine default-deny; every non-SIMULATED executor kind requires an explicit REVIEW + human-approval policy |

## 2. What OMNIA adopts from Magentic

1. **Cycle structure.** Work is divided into cycles with an explicit
   objective and a frozen task snapshot, so drift inside a cycle is
   detectable against the recorded `task_digest`.
2. **Progress as a first-class ledger**, not a log line: each step is an
   individually signed entry that can be audited years later.
3. **Re-plan as an event**, not an invisible restart: every re-plan is
   recorded with its reason and index, enabling post-hoc analysis of why
   orchestration stalled.

## 3. What OMNIA deliberately rejects

1. **Unbounded re-planning.** Magentic's inner loop can, in principle,
   keep re-planning while the model remains optimistic. OMNIA bounds it
   in the write path.
2. **Model-led completion.** `is_complete` is a governance decision,
   never a model's self-report.
3. **Ephemeral state.** A ledger that cannot be verified later is not a
   trust artifact; it is a note.

## 4. Interop outlook (A2A / MCP, stdlib-only)

- `MCP_CALL` already exists in `ALLOWED_EXECUTOR_KINDS`; governed MCP
  invocation can therefore ride the existing broker/gate path.
- A2A-style agent-to-agent exchange maps naturally onto the federation
  transport (Phase 91 SEAL/FRESHNESS/REPLAY/TRUST/QUARANTINE); a remote
  agent is just another allowlisted, quarantinable peer.
- Open gap: no network transport yet (Phase 91 spool is local); Ed25519
  and key rotation remain unbuilt. Progress-ledger receipts are
  algorithm-tagged, so a future crypto upgrade is a data migration, not
  a redesign.

## 5. Status

| Item | Status |
|---|---|
| Phase 92 Frontier Directorate | Delivered, 31/31 ×2, committed `9af5b94` |
| Phase 93 governed Progress Ledger | In flight (this module) |
| Magentic↔OMNIA hybrid outer loop engine (L9) | Not started |
| A2A/MCP live interop demo | Not started |
