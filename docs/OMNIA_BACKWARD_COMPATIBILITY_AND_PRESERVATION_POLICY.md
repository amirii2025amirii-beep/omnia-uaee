# OMNIA Backward Compatibility and Preservation Policy

Status: POLICY, locked 2026-12-27. Scope: all future OMNIA
development. Governing principle: new architecture is built ON TOP of
the existing architecture, never in its place.

## 1. Seven locked rules

1. All existing modules are preserved.
2. Inter-module relationships and dependencies are not changed without
   explicit authorization.
3. Previously built applications and behaviors are preserved.
4. Existing APIs and contracts remain compatible wherever possible.
5. New capabilities enter through complementary layers and extensible
   interfaces only.
6. No new change may disrupt previously working functionality.
7. Every change passes a compatibility test and must be reversible.

## 2. Three distinct concepts

- Preservation: the old components still exist.
- Compatibility: the old components still work and interconnect.
- Evolution: new capability is added without damaging either.
Preserving files alone is not sufficient; we must prove that
previously built applications still work.

## 3. The compatibility gate (how this policy is enforced)

Before any change reaches the master branch:

- full on-device pytest suite green (776 tests, 13 subtests as of the
  R2 receipt; re-run, never assumed);
- one-command setup demo green (UNKNOWN -> SUPPORTED -> DENY/DENY/ALLOW
  gate -> two-node federation);
- verify_bundle cross-validation 371/371 on the federation manifests;
- receipt chain extended + bundle backup + CLEAN status.

A change that cannot pass the gate is rejected, not force-fitted.

## 4. Layered evolution structure

OMNIA ORIGINAL (Modules, APIs, Workflows) -> COMPATIBILITY LAYER ->
New Agents / New Engines / New Systems -> EXTENDED OMNIA -> AUTONOMOUS
EVOLUTION. The compatibility layer is the only permitted contact
surface between the old and the new.

## 5. Relationship to existing governance

This policy extends, and is bound by: section 8 of
docs/OMNIA_PRODUCT_ARCHITECTURE_20261226.md (append-only evolution
governance) and section 9 of docs/UAEE_ROADMAP_20261226.md. It reorders
nothing in R1-R4 and changes no existing file or code.

## 6. Honesty boundaries

- The compatibility-gate numbers above are receipts as of 2026-12-27
  and must be re-run at each future gate.
- This document is a policy commitment; it contains no new
  implementation and no new claims beyond existing receipts.
