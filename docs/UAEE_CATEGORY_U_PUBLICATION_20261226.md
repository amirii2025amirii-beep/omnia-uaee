# PUBLIC FALSIFICATION BRIEF — "Category U" claim (OMNIA/UAEE)

Date: 2026-12-26. Version: 1.0 (R1 publication, roadmap
docs/UAEE_ROADMAP_20261226.md phase R1). This is a public claim plus
an explicit falsification protocol - not marketing. You are invited
to break it.

## 1. The claim

Definition. "Category U" = systems that do all three of:

(a) retrofit epistemically-graded evidence from historical,
    scattered, pre-platform sources (files, logs, old exports
    that were never produced by the platform itself);
(b) preserve UNKNOWN as a first-class state and forbid automatic
    elevation to any stronger status;
(c) allow verification outside the platform: an independent
    party can re-verify evidence (e.g., by rehashing) without
    trusting, or even contacting, the platform.

Claim, as of the study date 2026-12-26: **zero full members** of
Category U were found; two partial members (Apeiris - satisfies
(c) for its own signed corpus; TrustGraph - partial via W3C
PROV-O lineage). Both fail (a); neither shows (b).

## 2. Basis and its honest limits

The finding comes from a same-day, single-maintainer web study
(2026-12-26) covering ten profiled systems (Praesidia, Credo AI,
Check Point/Lakera, Arize Phoenix, Galileo, Apeiris, TrustGraph,
OpenLineage, MLflow, LangSmith), graded per-claim with vendor
checks [CV]. Known weaknesses, stated up front:

- Absence in a web search is absence-of-evidence, not
  evidence-of-absence. That is why this is a claim with a
  falsification protocol, not a verdict.
- Single maintainer, single day. Every "none found" is provisional.
- Provenance itself is an old field (Perez et al., "A systematic
  review of provenance systems", KAIS 57:495-543, 2018 - 25 most-
  referenced systems). Nothing here claims novelty in provenance
  per se; only membership counts inside Category U as defined.
- No claim is made about size, revenue, adoption, or being
  "largest" - explicitly NOT_ESTABLISHED.

## 3. What the claiming system actually does (context)

OMNIA/UAEE (this project) is a local-first, fail-closed evidence
engine: discovery manifests are hash-chained and append-only;
discovered evidence starts at UNKNOWN; verification requires a
live rehash matching a registered digest; authorization requires
status + policy + human approval (all three, else DENY); conflicts
are never silently resolved (both sides preserved + a conflict
ledger requiring human decision); revocation is live re-evaluation
(rehash every source again). A two-node federation cross-validated
371/371 hashes across independently built manifests. These are
implementation facts with on-device receipts in the project repo;
they are provided as context and are themselves falsifiable the
same way (run the public setup: one command, full test suite,
epistemic demo).

## 4. How to falsify the claim (protocol)

You break the claim by finding a full or additional partial member:

1. Identify a system (product, standard, or open-source project)
   satisfying (a), (b), and (c) of section 1.
2. For each condition, give public, checkable evidence: URL,
   documentation quote, or reproducible demo. A vendor marketing
   page without specifics does not count; quotes from docs, code,
   or papers do.
3. Boundary cases are welcome: if a system satisfies some but not
   all conditions, report it as a partial member with the exact
   failed condition(s).
4. Challenging the definition itself is also valid falsification:
   if (a)/(b)/(c) is gerrymandered so that only our own system
   fits, say so - a claim that survives only by definition is
   withdrawn, not defended.
5. Symmetry clause: if OMNIA/UAEE's own receipts are found
   non-reproducible (its public one-command setup does not run
   green, or its claimed statuses cannot be re-derived), the claim
   loses standing the same way.

Send findings to the maintainer contact in the project repo. Valid
falsifications upgrade, revise, or withdraw the claim (roadmap R1
exit gate); this document will be versioned accordingly.

## 5. Standing receipt chain (development provenance)

The claim's development is itself receipted in the project's git
history (single-device, local-first): competitive study 313d4d6 ->
population 260/260 cf55beb -> live sweep 6ba68c2 -> federation
9803899 -> productization tag omnia-v0.6-phase96 (052ee45) ->
this publication 786db0f. These receipts establish that the
claiming system was built and checked in the stated order; they do
not, and cannot, establish the universal negative in section 1.
That negative is exactly what section 4 invites the public to test.

## 6. Summary in one line

Ten systems profiled, zero satisfy all three Category-U
conditions as of 2026-12-26, two are partial - prove us wrong, or
make us narrow the claim; both outcomes are wins for the protocol.
