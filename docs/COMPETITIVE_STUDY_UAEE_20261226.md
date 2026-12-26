# UAEE — Formal Competitive Study (Phase 94N, 2026-12-26)

Companion to docs/TECHNICAL_DUE_DILIGENCE_UAEE_OMNIA_20261226.md
(TDD) and docs/OMNIA_ARCHITECTURE_PHASE94_20261226.md. Written for
the "all options" evidence regime: every external claim below is
graded and dated; nothing rests on file or record counts alone.

## 1. Method

Grades as in TDD section 0: D designed, I implemented (our own
verification), V verified with a live receipt, CV checked against
vendor-published material on 2026-12-26, CA vendor-asserted claim
not independently audited.

All external checks in sections 2-4 were performed online on
2026-12-26 (web study, single maintainer). Absence of a rival in a
web search is absence-of-evidence, not evidence-of-absence; that is
why section 5 caps the novelty verdict at D.

Literature anchor (section 6) fixes one corrected figure: the
canonical systematic review covers 105 resources / 25 systems, not
"250+".

## 2. Systems profiled

Ten systems total. Praesidia, Credo AI, Check Point/Lakera, Arize
Phoenix and Galileo were profiled in TDD section 4 and are not
repeated here. The five below are new in 94N.

### 2.1 Apeiris — open evidence substrate [CV] — nearest new find

apeiris.ai. Self-description: "an open, signed, machine-readable
evidence substrate — 12 verification domains, 653 controls, a
knowledge graph, and a verifiable manifest". Facts checked
2026-12-26:

- 653 machine-readable controls across 12 domains, framework
  mappings, evidence requirements, relationship/provenance graph;
  corpus free under CC BY 4.0. [CV]
- Every published artifact is SHA-256-pinned in an Ed25519-signed
  manifest (offline key); a live in-browser integrity verifier
  recomputes hashes; out-of-band reproduction via curl/Node is
  documented. [CV]
- Their own boundary statements: "A valid signature proves the
  bytes are authentic and unchanged ... it is not a claim that a
  control, mapping, or interpretation is semantically correct or
  operationally effective"; signature/hash mismatch = "fail-closed
  and stop". [CV]
- Live vs in development: the corpus, the provenance graph
  (thousands of typed nodes with provenance-carrying edges) and
  the verifier are live; "the runtime evaluation platform is in
  development"; "producing it from real runtime evidence is the
  platform, in development". [CV]

Key boundary for UAEE: Apeiris signs and verifies its own curated
knowledge corpus. It does not retrofit historical, scattered,
pre-platform evidence and does not carry an UNKNOWN-to-VERIFIED
epistemic chain over discovered files.

### 2.2 TrustGraph [CV]

Open source (Apache-2.0). Knowledge-graph platform with a
deterministic policy runtime for AI agents; uses W3C PROV-O for
provenance. Lineage covers data flowing through its own runtime;
no historical forensic retrofit, no evidence-status gate.

### 2.3 OpenLineage [CV]

Open standard (openlineage.io) for job/dataset/run lineage across
pipelines. An integration protocol, not an epistemic system: no
UNKNOWN preservation, no evidence gate, no conflict ledger.

### 2.4 MLflow [CV + peer-reviewed]

Experiment tracking and artifact registry. Its provenance support
is characterized as rudimentary in peer-reviewed assessment of ML
model management platforms. Tracks runs it hosts; not an
evidence-integrity system.

### 2.5 LangSmith [CV]

Commercial SaaS observability/tracing for LLM applications
(langchain.com). Execution telemetry for chains run on their
platform; closed; not evidence integrity, no independent verifier.

## 3. Ten-axis grid (UAEE column mapped to evidence)

1. Retrofit epistemic evidence from historical/pre-platform
   sources: UAEE core [V] — merge chain 89,027 entries,
   conflicts []. Strongest rival: none [CV x10].
2. Explicit UNKNOWN preserved, no auto-promotion: UAEE [I/V]
   (evidence_bridge.py, 868db4a). Rival: none found [CV].
3. Refusal to hash excluded/sensitive sources: UAEE [I/V].
   Rival: none [CV].
4. Append-only hash-chained manifest/ledger: UAEE [V] (merged
   manifests + provenance ledger). Rivals: Praesidia signed
   audit trail [CV] (runtime only); Apeiris signed corpus
   manifest [CV] (own corpus only).
5. Independent out-of-platform verification: UAEE [I/V]
   (94G2_VERIFY2 rehash outside the bridge). Rivals: Praesidia
   offline verifier [CV]; Apeiris in-browser + out-of-band
   verifier [CV]. Differentiator 6 is therefore "one of the
   few", not unique (errata 94N).
6. Conflict and negative evidence preserved, never silently
   resolved: UAEE [I/V] (merge v2, ledger). Rival: none [CV].
7. Discovery-source-snapshot anchor: UAEE [I/V]
   (provenance.py, 4e318fc; 130 claim pairs identified, 94M
   pending). Rival: none [CV].
8. Revocability — live re-evaluation rehashes every source:
   UAEE [I/V] (evaluate()). Rival: none [CV].
9. Runtime enforcement tied to evidence status: UAEE
   designed-to-shipped single-device [I]. Rivals: Praesidia
   shipped [CV]; Credo AI Research Preview [CV].
10. Scale proof: UAEE 89,027 records / 130 pairs on one device
    [V]. Rivals at production scale [CV]. UAEE "largest" is
    NOT_ESTABLISHED.

## 4. Category question

Definition attempt — "Category U": a system is a full member iff
all of (a) it retrofits epistemically-graded evidence from
historical, scattered, pre-platform sources; (b) it preserves
UNKNOWN and forbids automatic elevation; (c) verification is
possible outside the platform.

- Praesidia: (c) yes [CV]; (b) partial by its own admission;
  (a) no [CV]. Not a member.
- Apeiris: (c) yes for its own corpus [CV]; (b) not shown;
  (a) no. Partial.
- TrustGraph: partial on PROV-O; (a) no. Not a member.
- OpenLineage, MLflow, LangSmith, Credo AI, Lakera, Phoenix,
  Galileo: no axis (a). Not members.

Count on 2026-12-26: 0 full members, 2 partial (Apeiris,
TrustGraph), as defined above.

## 5. Formal verdict (four parts)

1. Overlapping systems exist: VERIFIED [V]. Ten profiled, with
   overlap on axes 4/5/9/10.
2. Architectural difference from each: IMPLEMENTED/VERIFIED [I/V]
   per axis, section 3.
3. No full rival inside Category U as defined: DEFENSIBLE [D],
   contingent on (i) the definition above, (ii) the 2026-12-26
   search, (iii) single-maintainer execution. Upgrade path:
   publish this document and have an independent searcher
   attempt to falsify category membership.
4. Largest in the world: NOT_ESTABLISHED. Rivals hold production
   scale [CV]; UAEE holds single-device scale [V].

## 6. Literature anchor

- Pérez, B., Rubio, J., Sáenz-Adán, C.: "A systematic review of
  provenance systems", Knowledge and Information Systems 57,
  495-543 (2018). DOI 10.1007/s10115-018-1164-3. The review
  identifies 105 relevant resources and the 25 most-referenced
  provenance systems. [CV, checked 2026-12-26] This corrects the
  earlier informal figure "250+ systems".
- MLflow's "rudimentary" provenance is a peer-reviewed
  characterization, not our own vendor comparison. [CV]
- Consequence: provenance is a long-established field. Any UAEE
  novelty claim must be located inside Category U (section 4),
  not in provenance per se.

Honesty note: this entire study is a same-day, single-maintainer
web study; treat every "none found" as [D] until independently
replicated.
