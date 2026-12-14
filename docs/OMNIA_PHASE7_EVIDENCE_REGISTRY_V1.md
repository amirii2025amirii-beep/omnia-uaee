# OMNIA Phase 7 — Evidence Registry v1 Architecture

## 1. Purpose and Architectural Scope
`Evidence Registry v1` (`jarvis/trust/evidence_registry_v1.py`) provides a standalone,
auditable registry for recording evidence items, tracking their registration lifecycle,
and linking them to claims managed by `Claim Engine v1`.

Design boundaries:
- Independent of `oadp_live` and `oadp_multi_provider`.
- Uses a dedicated SQLite store (`data/omnia_evidence_registry_v1.db` by default).
- Separates **evidence registration state** from **claim epistemic status**.
- Never marks claims or capabilities as `VERIFIED` automatically upon evidence
  registration or multi-source/multi-model agreement.

## 2. Core Contracts and Enumerations

### EvidenceKind
- `TELEMETRY`: Structured logs, metrics, or runtime telemetry outputs.
- `ARTIFACT`: Snapshots, files, or reproducible outputs.
- `DOCUMENT`: Specifications, design notes, or reference documents.
- `EXTERNAL_REF`: External identifiers, URLs, or external reports.
- `ATTESTATION`: Signed or attributed statements from an issuer or verifier.

### EvidenceLifecycleState (Registration State Only)
- `REGISTERED`: Active registered evidence record.
- `SUPERSEDED`: Replaced by a newer explicit evidence version.
- `RETRACTED`: Explicitly retracted or invalidated by an authorized actor with a reason.

### EvidenceLinkStance
- `SUPPORTS`: Evidence aligns with or supports a target claim.
- `CONTRADICTS`: Evidence conflicts with or challenges a target claim.
- `CONTEXTUALIZES`: Evidence provides scope, timing, or surrounding context.
- `VALIDATES_REF`: Evidence serves as an external validation reference for review.

## 3. Data Model and Integrity Guarantees
- **Deterministic `evidence_id`**: Derived as a UUIDv5 under a fixed OMNIA namespace from
  normalized `(kind, source_uri, content_digest, issuer_id, scope, collected_at)`.
- **Timezone-Aware Timestamps**: All timestamps (`collected_at`, `recorded_at`,
  `valid_from`, `valid_until`, `linked_at`, `occurred_at`) require explicit timezone
  information and are normalized to UTC ISO-8601.
- **Validity Window Check**: When both `valid_from` and `valid_until` are provided,
  `valid_from <= valid_until` is enforced.
- **Atomic Transitions & Append-Only History**:
  - `evidence_history` records creation and lifecycle transitions inside the same
    transaction as `evidence_records`.
  - Database triggers (`BEFORE UPDATE` and `BEFORE DELETE`) reject mutations on
    `evidence_history`.
- **Claim Links (`claim_evidence_links`)**:
  - Associates `claim_id` with `evidence_id`, `stance`, `actor_id`, `reason`, and
    `linked_at` with uniqueness on `(claim_id, evidence_id, stance)`.

## 4. Phase Status Note
This document and module define the Phase 7 architecture and data model. No feature
in `Evidence Registry v1` is claimed as `VERIFIED` prior to dedicated verification.
