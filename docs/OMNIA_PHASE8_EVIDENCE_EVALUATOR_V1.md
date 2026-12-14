# OMNIA Phase 8 — Evidence Evaluator v1 Architecture

## 1. Purpose and Architectural Scope
`Evidence Evaluator v1` (`jarvis/trust/evidence_evaluator_v1.py`) defines a standalone
evaluation layer that reads registered evidence items and claim-evidence links from
`EvidenceRegistry` and produces an auditable `AssessmentDecision` mapped to the
eight official OMNIA epistemic states (`UNKNOWN`, `OBSERVED`, `SUPPORTED`,
`CONTRADICTED`, `CONFLICTED`, `VERIFIED`, `STALE`, `REVOKED`), with optional
explicit application to `ClaimEngine`.

Design boundaries:
- Independent of `oadp_live` and `oadp_multi_provider`.
- Does not mutate existing legacy files or pre-existing databases.
- Separates read-only assessment (`evaluate_claim`) from explicit state transition
  application (`apply_assessment`).
- Strictly forbids automatic promotion to `VERIFIED` via evidence counts,
  source counts, or multi-model/multi-source consensus.

## 2. Core Contracts

### EvaluationPolicy
- `as_of`: Optional ISO-8601 timezone-aware reference timestamp for validity checks.
- `exclude_retracted`: Excludes `RETRACTED` evidence from active stances (default `True`).
- `include_superseded_as_weak`: Tracks `SUPERSEDED` evidence separately from active
  `REGISTERED` evidence rather than treating it as active primary proof.
- `independence_metadata_key`: Metadata key used to group independent sources
  (defaults to `"independence_group"`; falls back to `"ungrouped:<evidence_id>"`).
- `allow_verified_recommendation`: Default `False`; never promotes to `VERIFIED`
  automatically from evidence aggregation or consensus.

### AssessmentDecision
- Immutable (`frozen dataclass`) record capturing:
  - `claim_id`, `evaluated_at`, `recommended_status`
  - `supporting_evidence_ids`, `contradicting_evidence_ids`,
    `contextual_evidence_ids`, `excluded_evidence_ids`
  - `independent_supporting_groups`, `independent_contradicting_groups`
  - `verification_eligibility`, `rationale`

## 3. Mapping Rules to Official OMNIA States
- No active valid evidence -> `UNKNOWN`
- Only contextual or validation-reference links without `SUPPORTS`/`CONTRADICTS` -> `OBSERVED`
- Active `SUPPORTS` evidence without active `CONTRADICTS` -> `SUPPORTED`
- Active `CONTRADICTS` evidence without active `SUPPORTS` -> `CONTRADICTED`
- Both active `SUPPORTS` and active `CONTRADICTS` evidence -> `CONFLICTED`
- Linked evidence present, but expired relative to `as_of` -> `STALE`

## 4. Phase Status Note
This document and module define the Phase 8 architecture and contracts. No feature
in `Evidence Evaluator v1` is declared `VERIFIED` prior to dedicated verification.
