#!/usr/bin/env bash
# 015 (self-contained): bootstrap step 4 design doc - Design Drafter
# (tools/design_drafter.py). Step 010 remains reserved for the pending
# public-gist receipt; R1 stays open. Checksum-guarded, fail-closed,
# idempotent. Constants embedded (94N-fix).
F="docs/OMNIA_DESIGN_DRAFTER_DESIGN_20261228.md"
D_SHA="c79449d3893f063af40c2dbf749e3a444e21ff6ffb311a1768ce0f3d7e984b4e"
if [ -f "$F" ]; then echo "015_ALREADY_PRESENT"; exit 0; fi
mkdir -p docs
cat > "$F.new" <<'D15INNER'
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
D15INNER
echo "$D_SHA  $F.new" | sha256sum -c - >/dev/null 2>&1 || { echo "015_CHECKSUM_FAIL_NO_MV"; rm -f "$F.new"; exit 1; }
mv "$F.new" "$F"
echo "015_APPLIED"
