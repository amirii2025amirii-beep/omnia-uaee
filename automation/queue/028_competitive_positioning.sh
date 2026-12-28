#!/usr/bin/env bash
# 028 (self-contained): Competitive Positioning - evidence-based market
# record: competitor table, VERIFIED closest neighbor Qualixar OS
# (arXiv:2604.06392, checked 2026-12-28 per Evidence-First), five
# differentiation axes with honest status, strategic reframe
# (competitors -> future providers via gated licensed adapters), four-
# quadrant honest assessment, no uniqueness claim, R2 open. New design
# doc, checksum-gated, fail-closed, idempotent. Constants embedded
# (94N-fix).
F="docs/OMNIA_COMPETITIVE_POSITIONING_20261228.md"
D_SHA="c5c3f1a1a61fa4ce246426e7ae5fffd5d11f71fa8ea79b864ed3f3fdaa7e3f50"
if [ -f "$F" ]; then echo "028_ALREADY_PRESENT"; exit 0; fi
mkdir -p docs
cat > "$F.new" <<'CP28INNER'
# OMNIA — Competitive Positioning (evidence-based, 2026-12-28)

STATUS: DRAFT_TARGET (verdict DRAFT_PENDING_HUMAN_REVIEW). Fourth layer
of the recorded vision. Principle applied: Evidence-First — the one
named close competitor below was independently VERIFIED before being
recorded (web check 2026-12-28). No competitive-uniqueness claim is
made anywhere in this document.

## 1. The market truth (from the maintainer, recorded)

OMNIA has competitors. The serious ones are not only model builders but
companies aiming to become THE central layer for managing, coordinating,
and running AI. A distinction is drawn between "competitor in one
capability" and "competitor with a similar total vision."

Known players active in parts of OMNIA's target architecture (recorded
as market reality, not verified feature-by-feature):

| Player | Overlap area with OMNIA target |
|--------|-------------------------------|
| Microsoft | AI infrastructure, agents, coordination, governance |
| Google | model ecosystem, agents, tools, multimodal intelligence |
| AWS | agent execution infrastructure, model connectivity |
| OpenAI | models, agents, intelligent execution platform |
| Salesforce | autonomous agents, enterprise process execution |
| ServiceNow | agent coordination, workflow, operations management |
| IBM | enterprise intelligence, agent coordination and governance |
| UiPath | automation; human-robot-agent orchestration |

## 2. Closest verified neighbor: Qualixar OS (VERIFIED 2026-12-28)

- Evidence: arXiv:2604.06392 "Qualixar OS: A Universal Operating System
  for AI Agent Orchestration" (Apr 2026, single author);
  github.com/qualixar/qualixar-os (Elastic License 2.0).
- What it is (per its own paper): an application-layer runtime for
  heterogeneous multi-agent systems — 10 LLM providers, 8+ agent
  frameworks, 7 transports; 12 execution topologies; LLM-driven team
  design (Forge); three-layer model routing; consensus judge pipeline
  with Goodhart detection; HMAC-signed content attribution; MCP/A2A
  bridge; 25-command universal protocol.
- Honest overlap: agent orchestration, multi-provider model routing,
  some trust primitives (HMAC attribution). This means the "unified
  agent orchestration layer" idea is NOT unique to OMNIA — recorded
  as fact.
- Honest differences (OMNIA's recorded position, not marketing):
  a) Capability Genesis is LIVE in OMNIA (bootstrap ladder builds new
     tools under governance); Qualixar OS composes existing agents.
  b) Trust & Evidence is a FULL civilization track in OMNIA (Ed25519/
     HMAC receipts, fail-closed key policy with keyring rotation,
     append-only auditable ROADMAP, independent auditor) — vs.
     attribution signing.
  c) Intent-to-Reality (goal -> managed outcome) is OMNIA's core
     reframe, absent from Qualixar OS's recorded scope.
  d) Intelligence Synthesis across realms (not just agent topologies)
     is an explicit OMNIA axis.
  e) Human Sovereignty as an immutable principle with draft-only/
     never-merge tooling and human-only push.
  These differences are CLAIMS until independently validated (R2 open).

## 3. The five differentiation axes (from the maintainer; honest status)

1. Universal Intelligence — connect specialist intelligences, no
   dependency on one model. LIVE DIRECTION (no resident model; Ed25519/
   HMAC algorithm independence).
2. Intelligence Synthesis — combine intelligence types for problems no
   single engine solves. SEED (repair_loop's static+execution+suite
   evidence pattern).
3. Capability Genesis — create new capabilities/engines when none fit.
   LIVE-CORE (completed bootstrap ladder, gated).
4. Trust & Evidence — result validation, evidence provenance,
   auditability. LIVE (trust_core_v1, receipts, auditor, ROADMAP 1-17).
5. Intent-to-Reality — human intent to verifiable real-world outcome.
   SEED (spec/outline artifacts; Phase 100 Intent Ledger candidate).

## 4. Strategic reframe (from the maintainer, recorded)

OMNIA's goal is not to fight Microsoft or Google; it is to build the
infrastructure that can coordinate THEIR intelligence and capabilities
— and those of every provider — inside an independent ecosystem, within
each provider's access and license terms. Under this reframe, today's
competitors can become tomorrow's providers of intelligence or
capabilities to the OMNIA ecosystem. Federation (supersystem 13) and
the adapter discipline (every connection behind a gated, licensed,
revocable adapter — no hardcoding) are the architectural expression of
this; both are not-started and require their own design docs and gates.

## 5. Honest assessment (four quadrants, from the maintainer)

- Vision: ambitious and broad — recorded.
- Documented architecture: being recorded and versioned (steps
  025-027 + this document).
- Implementation: the gap between architecture documents and
  operational capability is real and open; the live kernel is trust +
  capability genesis + controlled execution + self-audit.
- Global competition: no uniqueness claim possible; the category
  hypothesis is validated only by market review and independent
  falsification (R2 open).
CP28INNER
echo "$D_SHA  $F.new" | sha256sum -c - >/dev/null 2>&1 || { echo "028_CHECKSUM_FAIL_NO_MV"; rm -f "$F.new"; exit 1; }
mv "$F.new" "$F"
echo "028_APPLIED"
