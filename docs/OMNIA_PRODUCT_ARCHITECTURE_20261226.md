# OMNIA - Autonomous Evolution Intelligence (product architecture vision)

Date: 2026-12-26. Status: DESIGN [D] unless a line is explicitly
cross-referenced to a committed artifact or a 0600 receipt in
~/uaee_inventory/. Research attribution recorded as stated by the
maintainer: Amir Amiri, Independent Security Researcher. This document
records the product-level architecture vision alongside
docs/UEI_VISION_20261226.md; it does not replace the roadmap and does
not reorder R1-R4.

## 1. Core idea

An autonomous intelligence infrastructure that turns human requests
into executable goals, plans them, builds software and agents, uses
tools, evaluates results, repairs errors, and - only within explicit
authorization scopes - extends its own capabilities. Architectural
rule: receiving a request never grants unlimited execution authority;
no agent gains execution rights merely by producing a plan or answer.

## 2. Fifteen subsystems (aspirational; current placement in brackets)

L1  OMNIA Interface           [none; Termux CLI is the only entrypoint]
L2  Intent Engine             [none]
L3  Cognitive Core            [none; v0.3 agents are local demos]
L4  Execution Planner         [none]
L5  Multi-Agent Orchestrator  [v0.3 demo layer, non-executing]
L6  Execution Engine          [none]
L7  OMNIA Trust Core          [IMPLEMENTED - see section 3]
L8  Memory and Knowledge Infra [manifests + ledger, partial]
L9  Feedback and Recovery     [fail-closed setup gates, partial]
L10 Self-Development Engine   [not started]
L11 Evolution Engine          [not started]
L12 Security and Governance   [policy + authorization gate, partial]
L13 Federation and Distributed [two-node federation, receipted]
L14 API and Developer Ecology [none]
L15 Deployment and Operations [install_omnia.sh / setup_omnia.py]

## 3. What is already receipted [I] vs design [D]

- Trust Core chain UNKNOWN -> OBSERVED -> SUPPORTED -> VERIFIED ->
  AUTHORIZED -> EXECUTED -> RECORDED -> AUDITED: implemented and
  receipted [I]. Side states STALE / CONTRADICTED / REVOKED: [D].
- Evidence registry, provenance (260/260 sweep, single-source caveat),
  authorization gate (ALLOW only with all three), two-node federation
  (371/371 cross-validation), standalone verifier (tool-test 371/371,
  maintainer-run, not independent attestation): [I].
- Everything else in this document: DESIGN [D] or NOT_ESTABLISHED.
- Governance principle adopted by design: successful execution is not
  proof of correctness; performed / result received / result tested /
  result verified / independently validated are distinct states.

## 4. Self-development and evolution constraints [D]

Any self-generated version: must not be able to remove its own
security limits, permissions, or approval mechanisms; must preserve
rollback; must pass isolated build, automated tests, security review,
independent validation, and human authorization before release. Three
separate environments (production / development / validation) are
required by design. Producing an idea and proving its usefulness are
not the same state.

## 5. Technology candidates [options, not commitments]

Suggested stack (Python/FastAPI, React/Next.js, PostgreSQL, pgvector,
Redis, NATS/RabbitMQ, Docker, Kubernetes, OpenTelemetry, OAuth2/OIDC,
Ed25519/SHA-256) is a list of options to evaluate; nothing beyond
Python 3.13 + pytest + git is verified in the current implementation.
Key policy stands: env or 0600 files only.

## 6. Staging [D]

P0 Trust Foundation (current) -> P1 Autonomous Core -> P2 Agent
Orchestration -> P3 Execution Platform -> P4 Memory Infrastructure ->
P5 Self-Healing -> P6 Self-Development -> P7 Evolution Engine ->
P8 Federation -> P9 Enterprise Platform. P0 is the only stage with
receipted work today.

## 7. Honesty boundaries

- This document is an architecture vision, not a capability claim.
- Only lines labeled [I] reference committed artifacts and 0600
  receipts; every other capability is DESIGN [D].
- Market, buyer, valuation, and adoption framing: NOT_ESTABLISHED
  (roadmap section 2).
- The vision does not reorder R1-R4: R1 publication (public repo +
  forum post) and R2 independent attestation remain the open gates;
  the 95b / phase 97 queue is unchanged.


## 8. Architecture evolution governance (locked, 2026-12-26)

The product architecture evolves append-only under five locked rules:

1. No existing layer, subsystem, capability, principle, definition, or
   architecture decision is ever removed.
2. No existing section is rewritten or weakened because of a new
   design.
3. New capabilities enter only as complementary layers, subsystems, or
   mechanisms.
4. The previous architecture is preserved as the base and the design
   history.
5. Every change is traceable, versioned, and reversible: git history,
   the receipt chain, and the bundle backups are the mechanisms.

Consequence: this document and docs/UEI_VISION_20261226.md are
append-only records. Superseded statements stay in place with their
original status labels; later sections may only reference or narrow
them explicitly, never silently overwrite them.
