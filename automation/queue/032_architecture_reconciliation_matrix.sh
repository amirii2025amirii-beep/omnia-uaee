#!/usr/bin/env bash
# 032 (self-contained): Architecture Reconciliation Matrix - single
# authoritative map binding the 15 BASE subsystems (owners of
# implementation, per docs/OMNIA_PRODUCT_ARCHITECTURE_20261226.md
# section 2 + docs/ARCHITECTURE.md trust chain) to the 35-number target
# taxonomy (owners per one of the 15, no 36th supersystem; consolidation
# over addition per maintainer decision). Records the reconciliation
# principle, the 15x12-field matrix (responsibility, inputs, outputs,
# dependencies, interface, trust requirement, honest live status,
# evolution path, acceptance test), two OWNERLESS GAPS (L15 Deployment
# has no owner in the 35 taxonomy; L3 has no implementation/test), the
# federation governance constraint (external stakeholder can never
# write the ledger, sign as OMNIA, or change policy; inbound trust is
# always recomputed locally from evidence), and the 4-part acceptance
# rule. New doc, checksum-gated, fail-closed, idempotent. Constants
# embedded (94N-fix).
F="docs/OMNIA_ARCHITECTURE_RECONCILIATION_MATRIX_20261228.md"
D_SHA="8d183adc335f477a5f87e23ab1699e87efe6ddb0eff9b60f3117a277b2b9a712"
if [ -f "$F" ]; then echo "032_ALREADY_PRESENT"; exit 0; fi
mkdir -p docs
cat > "$F.new" <<'RM32INNER'
# OMNIA — Architecture Reconciliation Matrix (2026-12-28)

STATUS: DRAFT_TARGET (verdict DRAFT_PENDING_HUMAN_REVIEW). Step 032 per
the maintainer's directive: consolidation over addition — no new
supersystems until the architecture is reconciled. Reconciles the three
recorded architectures into ONE map: the 15 BASE layers (implementation
spine, docs/OMNIA_PRODUCT_ARCHITECTURE_20261226.md L1-L15), the 35
supersystems (target taxonomy, docs/OMNIA_SEVEN_DOMAINS_35_SUPERSYSTEMS_
20261228.md), and OMNIA Meta-OS (control layer, no special standing).

RECONCILIATION PRINCIPLE (binding): the 15 base layers own
IMPLEMENTATION; the 35 supersystems are the TARGET TAXONOMY. Every
35-number maps to exactly ONE base-layer owner. Where a capability
appears in both (Intent-to-Reality, Self-Evolution, Memory, Agents,
Trust), the base layer is the single owner and the 35-number is its
target name — no duplicate ownership, no parallel layers.

## 1. The matrix (15 base layers x required fields)

Legend for status: LIVE (running, tested, receipted) / LIVE-CORE /
PARTIAL / SEED (artifact pattern exists) / NOT STARTED.
Trust states are the LIVE trust chain of docs/ARCHITECTURE.md:
UNKNOWN -> OBSERVED -> SUPPORTED -> VERIFIED -> AUTHORIZED -> EXECUTED
-> RECORDED -> AUDITED (side states STALE/CONTRADICTED/REVOKED: design).

| Base | Name (owner of) | -> 35 # | Responsibility | Inputs | Outputs | Deps | Interface | Trust/evidence requirement | Status | Evolution path | Acceptance test |
|---|---|---|---|---|---|---|---|---|---|---|---|
| L1 | OMNIA Interface | 35 Human-AI Civilization Interface | single human entrypoint | human goals | typed artifacts | L2 | CLI (today: Termux) | every accepted goal receipted | NOT STARTED (Termux CLI informal) | formal CLI contract | goal->artifact round-trip test |
| L2 | Intent Engine | 21 Intent-to-Reality | goal -> typed executable artifact | human goal | spec/outline JSON (checksummed) | L3, L4 | artifact schema | artifact sha in receipt; maintainer-authored | SEED | Phase 100 Intent Ledger | schema-validation test |
| L3 | Cognitive Core | 01 Core + 03 Multi-Model Reasoning | reasoning | artifacts | analysis + plan | L4 | engine-agnostic | outputs carry confidence; multi-model rule (027) | NOT STARTED (assisted models, honest) | adapters per engine (028) | none yet — must be defined first |
| L4 | Execution Planner | 25 Workflow Orchestrator | plan -> ordered gated steps | plan | queue steps | L5, L6 | automation/queue | one step per run; checksum gates | PARTIAL (apply_next ordering) | dependency graph | idempotency + fail-closed tests |
| L5 | Multi-Agent Orchestrator | 22 Agent Civilization | specialist agents, draft-only | artifacts | drafts + verdicts | L6, L7 | tool CLIs | DRAFT_PENDING_HUMAN_REVIEW; never merge | SEED (4-agent ladder) | cross-review (029 section 6) | per-tool behavioral tests (exist) |
| L6 | Execution Engine | 23 Universal Execution Fabric | controlled execution | approved steps | applied changes + commits | L7 | apply_next.sh | pre checksum gate, post receipt, AUDIT_OK | LIVE | device fleets | tamper-gate exit 1 tests |
| L7 | OMNIA Trust Core | 26 Trust Core + 27 Evidence + 28 Provenance | receipts, signing, authorization, ledger | events | 0600 receipts, hash-chained ledger | none (leaf) | trust_core_v1 API | full chain UNKNOWN->AUDITED; side states in design | LIVE (signing policy + keyring, ROADMAP 17) | OBSERVED/INFERRED/UNKNOWN fields (recorded) | 20/20 test files green |
| L8 | Memory & Knowledge | 33 Universal Memory Fabric | continuity, provenance of decisions | receipts, ROADMAP | append-only history | L7 | ledger + docs | append-only; checksum-verified | PARTIAL (ledger + ROADMAP 1-17) | expiry/correction/ACL (046 vision) | auditor integrity check (exists) |
| L9 | Feedback & Recovery | 31 (rollback half) | safe return | bundle backups | verified restore point | L6 | bundlebackup | verified complete history | PARTIAL | automated verify | bundle ref count check |
| L10 | Self-Development Engine | 12 Genesis + 13 Foundry + 15 Validation | capability genesis loop | gaps | new gated tools | L4, L7 | queue steps | design->draft->test->demo->HUMAN GATE->adopt->receipt | LIVE-CORE (ladder ran 4x) | tools -> engines (029) | 4 completed ladder cycles |
| L11 | Evolution Engine | 31 Self-Evolution + 11 (35) Capability Discovery | controlled self-improvement | audit findings | debt ledger entries | L7, L8 | governance_audit.py | read-only, no special standing; AUDIT_OK/AUDIT_FAILED | LIVE | findings -> queue steps | 5/5 auditor tests + on-device AUDIT_OK |
| L12 | Security & Governance | 30 Governance & Authorization | policy, permissions, change control | all operations | allow/deny, gates | all | default-deny policy | no operation without identity+auth+evidence (principle 3) | LIVE (gate + checksums + human-only push) | Meta-OS integration | default-deny tests (exist) |
| L13 | Federation & Distributed | 10 Federation Network | cross-instance cooperation | attested receipts | FederationEnvelope | L7 | fail-closed envelope | no key material sharing; fail-closed export | PARTIAL (two-node, 371/371 receipted) | sovereignty rule (section 3) | cross-validation sweep |
| L14 | API & Developer Ecology | 09 Cross-Intelligence Protocol | standard interop contracts | - | protocol specs | L13 | - | versioned specs | NOT STARTED | protocol after adapters (028) | interop conformance suite |
| L15 | Deployment & Operations | (no 35 owner) | install, run, operate | repo | running instance | L6 | install_omnia.sh, setup_omnia.py | checksums in manifest | PARTIAL | explicit 35-entry or documented exception | install smoke test |

## 2. Duplicates and ownerless responsibilities (requirement 9)

- Duplicates resolved by the Reconciliation Principle above: 21<-L2,
  31<-L11 (discovery half -> L10), 33<-L8, 22<-L5, 26/27/28<-L7,
  30<-L12, 23<-L6, 10<-L13. One owner each.
- OWNERLESS GAP #1: L15 Deployment has NO owner in the 35 taxonomy —
  recorded, decision deferred to the maintainer (add a 36th entry or
  document the exception).
- OWNERLESS GAP #2: L3 Cognitive Core has no live implementation and
  no acceptance test — nothing may claim Domain-1 capabilities until
  one exists.

## 3. Federation sovereignty (binding constraint, maintainer)

Global Intelligence Federation must cooperate with systems OUTSIDE
OMNIA without ceding control of security, identity, data, or trust.
Architectural anchors that already exist: FederationEnvelope is
fail-closed (export only of attested receipts/policy); the keyring
model shares key_ids, never key material; the adapter discipline
(028) makes every external connection gated, licensed, revocable, and
un-hardcoded. Binding rule for all future federation work: an external
party can never write into the ledger, sign as OMNIA, or alter policy;
inbound trust is always recomputed locally from evidence.

## 4. Acceptance-criteria rule (requirement 10)

Every subsystem, before leaving NOT STARTED/SEED, must declare: (a) at
least one behavioral test, (b) a 0600 receipt format it emits, (c) one
auditor-checkable invariant, (d) one fail-closed guard. LIVE systems
already satisfy this; it is the standing admission requirement for all
future ones.

## 5. Honest summary

Spine: 15 layers, of which 4 LIVE (L6, L7, L11, L12), 3 LIVE-CORE/
PARTIAL-plus (L10, L13, L8/L9 PARTIAL), 1 SEED (L5), 2 NOT STARTED
(L1, L3, L14), 1 PARTIAL (L4, L15). The 35-supersystem taxonomy is
fully recorded as target; Meta-OS ancestors live (debt ledger +
auditor + human gate). No claim beyond this matrix.
RM32INNER
echo "$D_SHA  $F.new" | sha256sum -c - >/dev/null 2>&1 || { echo "032_CHECKSUM_FAIL_NO_MV"; rm -f "$F.new"; exit 1; }
mv "$F.new" "$F"
echo "032_APPLIED"
