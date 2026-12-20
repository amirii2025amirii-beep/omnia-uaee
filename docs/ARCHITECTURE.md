# OMNIA Architecture

OMNIA is a trust-governance and multi-AI orchestration system — explicitly
NOT a chatbot. Its governing principle:

> Power is granted only by explicit policy + approval + auditable receipts.
> Nothing is ever "removed from control"; every capability is bounded,
> signed, and independently verifiable. All paths fail closed.

This document reflects the code as of Phases P0–P8 + Phase 84 (all closed).

## 1. Layer Map (L1 → L9)

| Layer | Component | File | Role |
|---|---|---|---|
| L1 | ReceiptSigner | `receipt_signing.py` | Ed25519 (PyNaCl) or HMAC-SHA256 signing of receipt hashes |
| L2 | Universal data model | `universal_data_model.py` | `canonical_digest` + strict field validation |
| L3 | SQLiteLedger | `ledger_store.py` | Append-only, hash-chained receipt persistence |
| L4 | AuthorizationGate + PolicyRule/PolicyEngine | `authorization_gate.py`, `policy_engine.py` | Explicit-policy decisions (default deny) |
| L5 | ExecutionBroker | `execution_broker.py` | Gate-decided execution producing signed ExecutionReceipts |
| L6 | GovernedRuntime | `runtime_facade.py` | Facade binding L3–L5: rule → gate → handler → signed receipt |
| L7 | GovernanceProxy | `governance_proxy.py` | Single-writer thread owning a GovernedRuntime (sqlite thread affinity) |
| L8/P6 | FederationEnvelope | `federation_envelope.py` | Fail-closed export of attested receipts/policy between nodes |
| L9 | IndependentAttestator | `independent_attestator.py` | Out-of-band read-only ledger verification |
| — | SelfEvolutionCycle/Runner | `self_evolution.py`, `self_evolution_runner.py` | Governed self-evolution pipeline (Phase 83) |

## 2. Core Contracts

### 2.1 Signing and digests

- `ReceiptSigner(key=None)`: Ed25519 when PyNaCl is available (32-byte key),
  otherwise HMAC-SHA256 with an expanded key
  (`sha256(b"omnia-hmac-expand:"+key)`). Default key: env
  `OMNIA_SIGNING_KEY`, else auto-created `~/.omnia/receipt_signing.key`
  (mode 600, parent dir 700). `sign(message) -> (alg, hex)`,
  `verify(message, alg, sig_hex) -> bool`.
- `canonical_digest(payload)`:
  `sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False,
  separators=(",",":")).encode()).hexdigest()` — the single canonical
  binding used everywhere.

### 2.2 Receipt chain (L3)

`SQLiteLedger` persists receipts in an append-only table. Every receipt
stores its own `receipt_hash` (canonical digest of its payload) and
`prev_receipt_hash`, forming a hash-linked chain; each entry is signed by
the runtime's signer. Statuses: `EXECUTED`, `BLOCKED_BY_GATE`,
`EXECUTION_FAILED` (with `EXECUTION_ERROR:{type}:{msg}` notes). A handler
exception NEVER kills the runtime — it becomes a signed failure receipt.

### 2.3 GovernedRuntime (L6)

`GovernedRuntime(*, db_path, signing_key=None)`: `add_rule(PolicyRule)`,
`register_executor(kind, handler)`. `execute(...)` → gate decision →
`handler(dict(arguments))` → signed receipt chained into the ledger.
`audit()` returns an independent recheck: `receipt_count`, `chain_valid`,
`signatures_valid`, `ledger_readable`.

### 2.4 GovernanceProxy (L7)

sqlite3 connections are thread-affine, so the GovernedRuntime is
constructed INSIDE a dedicated governance thread (with a `configure(rt)`
callback), and every caller reaches it through a request queue. Any
configure failure leaves the proxy serving the error forever — fail-closed,
never silently degraded. Callers: `execute`, `audit`, `close`.
Since Phase 84 the demo script imports this shared module (no local copy).

## 3. Independent Verification (L8/L9)

### 3.1 IndependentAttestator (L9)

A component that did NOT produce the receipts opens its own read-only
(`mode=ro`) sqlite connection directly on the ledger file, per `attest()`
call, and verifies: chain links, receipt hashes, signatures, statuses,
kinds, required fields. Gap codes: `LEDGER_UNREADABLE`,
`RECEIPT_HASH_MISMATCH`, `CHAIN_LINK_BROKEN`, `UNKNOWN_STATUS`,
`UNKNOWN_KIND`, `MISSING_FIELD`, `SIGNATURE_INVALID`.
`attested = chain_valid and hashes_valid and signatures_valid and not gaps`.

### 3.2 FederationEnvelope (L8/P6)

Export is fail-closed: the source ledger must FIRST attest clean via the
L9 attestator — an unattested ledger is NEVER exported
(`EXPORT_BLOCKED_SOURCE_NOT_ATTESTED`). The envelope carries raw receipt
rows plus an optional policy snapshot, sealed with the signer, so a peer
node can independently re-verify everything it receives.

## 4. Self-Evolution Pipeline (Phase 83)

Stages: `DISCOVER → PROPOSE → GOVERNED_PLAN → EXECUTE → EVALUATE →
ATTEST → POST_DEPLOYMENT_AUDIT`.

Every transition emits a signed, hash-linked `TransitionReceipt` bound to:
cycle_id, sequence, from_stage, to_stage, actor_id, input_digest,
output_digest, code_version, validation, approval_ref, requested_at, and
the previous transition hash. A signed receipt alone proves nothing —
it proves what it is bound to.

Guarantees:
1. **Fail-closed** — invalid transition, failed validation
   (`VALIDATION_FAILED_AT:<stage>`), denied/missing approval, missing
   handler, or a stage exception HALTS the cycle; a halted cycle accepts
   no further transitions. Every halt is recorded in the chain as a
   signed FAIL receipt.
2. **Human approval gate** — entering EXECUTE requires a non-empty
   `approval_ref` AND an approval callback returning "APPROVED";
   default-deny (no callback ⇒ `APPROVAL_DENIED`).
3. **No self-attestation** — the actor entering ATTEST must differ from
   the PROPOSE and EXECUTE actors (`SELF_ATTESTATION_BLOCKED`).
4. **Independent attestation** — ATTEST prefers a real IndependentAttestator
   over the proxy's ledger; `attested == False` fails the stage.
5. **Post-deployment audit** — the audit stage receives the ATTESTATION
   REPORT, never the executor's own claim.
6. **Rollback evidence** — input/output digests in the receipts prove
   exactly what a controlled compensation would need to reverse.

`SelfEvolutionRunner` wires the cycle to real components: EXECUTE requires
a handler (canonical wiring calls a GovernanceProxy, so every real action
also carries its own signed execution receipt). `snapshot()` +
`verify_snapshot()` let any party re-derive the whole chain without the
cycle object.

## 5. Operational Invariants

- API keys (e.g. `OMNIA_OPENROUTER_KEY`) live ONLY in `$HOME/.omnia_env`
  (mode 600), outside the repository. Signing keys per §2.1.
- Device tests are invoked ONLY as
  `python3 -m unittest discover -s tests -p "<module>.py"` — never by
  dotted name (a rogue `tests` package in site-packages shadows the repo's).
- Simulated executors never touch real effects; live-model calls are
  bounded by policy rules and produce receipts like any other action.
- A git bundle backup (`scripts/backup_bundle.sh`) is taken after every
  commit (and after every amend) to `$HOME/storage/shared/`.

## 6. Verification

`bash scripts/run_omnia_tests.sh` runs all governance test modules
(unittest discovery) and prints `ALL_GOVERNANCE_CHECKS_PASSED` /
`ALL_OMNIA_TESTS_PASSED` only when everything is green. Modules covered
include the policy gate, broker, ledger, proxy, attestator, federation
envelope, self-evolution cycle, and the end-to-end self-evolution runner
(real GovernanceProxy + real IndependentAttestator + tamper detection).

Open, accepted items are tracked in `docs/TECH_DEBT_REGISTER.md`.
