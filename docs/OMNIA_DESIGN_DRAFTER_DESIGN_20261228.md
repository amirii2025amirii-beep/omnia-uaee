# OMNIA Design Drafter - design (Phase 98, bootstrap step 4, 2026-12-28)

Completes the bootstrap ladder (steps 1-3 shipped: repair agent,
test-writer, module builder). Assisted scenario: the tool DRAFTS a
design document from a maintainer-written outline; the maintainer
reviews and rewrites freely; nothing reaches master without the full
cycle (checks -> FULL suite -> receipt -> human gate).

## 1. What the tool does

    python tools/design_drafter.py --outline <outline.json> --allowed-scope <paths>

- Input: a JSON outline (target doc path under docs/, title, ordered
  sections with bullet strings) - written by the maintainer.
- Output: a DRAFT markdown document (NEW file only) rendering the
  outline with a fixed honesty header stating the draft's origin and
  verdict DRAFT_PENDING_HUMAN_REVIEW.
- 0600 receipt (OMNIA_RECEIPT_DIR honored); OMNIA_REPO_ROOT override
  for isolated tests.

## 2. Fail-closed rules

- Missing/malformed outline (bad JSON, empty title/sections, bad
  names) or path outside the declared allowed scope: rejected with a
  receipt, exit 2.
- Refuses to overwrite an existing document.
- Path escape rejected (absolute or .. segments); targets restricted
  to docs/.

## 3. Honesty boundaries

- The tool renders and formats; it does not design. Every technical
  claim in an adopted design is attributable to the maintainer.
- One controlled demo recorded in the ROADMAP (next free section);
  adoption via a queue step with the BCP gate (full pytest) before
  master. R2 remains open.
