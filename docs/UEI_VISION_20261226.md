# UEI — Universal Evidence Infrastructure (design vision)

Date: 2026-12-26. Status: DESIGN [D] unless a line is explicitly
cross-referenced to a committed artifact or a 0600 receipt in
~/uaee_inventory/. This document extends, and does not replace,
docs/UAEE_ROADMAP_20261226.md; UEI is the long-horizon umbrella for R5/R6
and does not reorder R1-R4.

## 1. Core idea

A layer, independent of any model, vendor, language, or cloud, that turns
digital claims, AI decisions, autonomous actions, transactions, and
organizational events into traceable, measurable, revocable, verifiable
units. Not another model, agent framework, or audit tool: infrastructure
that models, agents, companies, banks, and states can attach to for
proving claim credibility and action authority.

## 2. Relationship to receipts that already exist

- UAEE / EvidenceBridge: manifest-anchored live-rehash verification,
  UNKNOWN preserved, fail-closed classify/register/verify/evaluate [I].
- UNKNOWN as a first-class computed state, not a data defect: the chain
  UNKNOWN -> OBSERVED -> SUPPORTED -> VERIFIED -> AUTHORIZED -> EXECUTED
  -> RECORDED -> AUDITED is implemented and receipted [I].
- ProvenanceLedger: 260 links over 130 CLAIM pairs, live sweep
  SUPPORTED 260/260, zero UNKNOWN/DISCOVERY_CHANGED [I] (single-source
  caveat applies: roadmap section 2; receipts 174d2492..., c2c61d39...).
- Federation: two-node hash-bearing manifest exchange, node B rebuilt
  independently, 371/371 hash cross-validation, append-only federal
  manifest, zero-line conflict ledger written as a receipt [I]
  (receipts 5af4d4a7..., c4763284..., e3b0c442...; commit 9803899).
- Authorization gate: evaluate_authorization(status, policy, human)
  -> ALLOW only with all three; live demo DENY/DENY/ALLOW [I].
- One-command productization: install_omnia.sh / setup_omnia.py,
  770 on-device tests, tagged omnia-v0.6-phase96 @ 052ee45 [I].
- Everything else in this document: DESIGN [D] or NOT_ESTABLISHED.

## 3. Five research axes (each must become reproducible work, not prose)

1. Evidence-State Calculus [D]. A mathematical account of the epistemic
   state of a claim: what was actually observed, what is merely claimed,
   which independent evidence supports it, whether evidence shares an
   origin, whether it contradicts, whether it is stale, what remains
   unknown, which experiment could falsify it, and which conditions
   convert it into action authority. Key rule: a claim repeated in N
   sources must never count as N independent witnesses. Output must be
   a reproducible computation, not a fuzzy trust score.
2. Evidence Independence Theory [D]. Dependency graphs over sources:
   primary origin vs republishers vs shared-feed consumers; infection
   analysis when one origin is polluted. Directly targets the 94P
   single-source caveat (all 260 links trace to one ledger); success
   would upgrade that caveat from "known weakness" to "measured".
3. Bounded Proof of Non-Occurrence [D; primitive exists]. Prove absence
   only within an explicit scope: observation sources, time coverage,
   logging limits, blind spots. A working primitive already exists: the
   Phase 95 conflict ledger written at zero lines with the empty-input
   hash (e3b0c442...) is a scoped, receipted non-occurrence statement.
   The theory generalizes this; absolute absence claims are forbidden.
4. Evidence Entropy [D]. A measure of how much independent, reliable
   information an evidence set carries about one claim: origin
   independence, coverage, reproducibility, tamper resistance,
   freshness, logical consistency, falsifiability, residual unknowns,
   shared-source dependence. Must be benchmarked against baseline
   methods under a protocol published in advance (roadmap R5).
5. Proof-Carrying Action [D; partial implementation]. No consequential
   action without a checkable proof bundle: agent identity, authority
   proof, evidence package, provenance validation, independent
   verification, risk/policy evaluation, human or organizational
   approval, execution permission, signed execution receipt,
   post-execution audit. The existing gate (DENY/DENY/ALLOW demo,
   0600 receipts) is the seed; the theory and the vendor-independent
   bundle format are [D].

## 4. Layer map (aspirational; current placement in brackets)

L0  Reality Ingestion           [EvidenceBridge ingest, partial]
L1  Evidence Identity           [manifest sha256 anchoring, partial]
L2  Provenance Graph            [ProvenanceLedger, single-source]
L3  Evidence-State Calculus     [status chain, no formal calculus]
L4  Contradiction Engine        [conflict ledger semantics, minimal]
L5  Unknown & Absence Engine    [UNKNOWN preserved; non-occurrence D]
L6  Independent Verification    [two-node federation; mesh is D]
L7  Agent Identity & Authority  [designed, phase 97 queue]
L8  Proof-Carrying Execution    [authorization gate, partial]
L9  Continuous Trust Monitor    [not started]
L10 Evidence Exchange Protocol  [R6, designed]
L11 Global Evidence Economy     [NOT_ESTABLISHED]

## 5. Universal Evidence Protocol (UEP) [D]

A versioned, open interchange spec derived from the federal manifest
format (roadmap R6): vendor-independent, database-independent,
cloud-independent, runnable locally, validatable between organizations.
R6 exit gate stands: one external implementation attempt. Standard
adoption remains NOT_ESTABLISHED until third parties transact.

## 6. Verification mesh and authority firewall [D]

Independent verifier network without data-ownership transfer; verifier
disagreement is recorded, never averaged away; consensus among models is
not proof (matches the locked decision: conflicts are never silently
resolved). Agent authority layer must coexist with emerging IETF work on
agent identity and delegation, not fork it.

## 7. Honesty boundaries

- All market, revenue, customer, valuation, and adoption framing in the
  UEI vision is aspiration, NOT_ESTABLISHED (roadmap section 2).
- Layer counts and diagrams are design, not receipts.
- The five axes become real only via published specs, reproducible
  algorithms, public benchmarks, and reference implementations - the
  same bar as the R1-R6 exit gates.

## 8. Sequencing

UEI does not reorder the roadmap: R1 (publication + falsification) and
R2 (external attestation, third-party reproduction of 260/260) remain
next; R5 is where Evidence Entropy and Independence Theory land; R6 is
the protocol layer. Phase 95b (three-node, second device) and phase 97
(multi-agent demo) stay as registered.
