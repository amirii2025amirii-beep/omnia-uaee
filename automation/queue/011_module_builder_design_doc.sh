#!/usr/bin/env bash
# 011 (self-contained): bootstrap step 3 design doc - Module Builder
# (tools/module_builder.py). Step 010 is reserved for the Gist receipt
# (public gist pending; R1 stays open until then). Checksum-guarded,
# fail-closed, idempotent. Constants embedded (94N-fix).
F="docs/OMNIA_MODULE_BUILDER_DESIGN_20261227.md"
D_SHA="0ae8f3fd896fb998295ef10d8547c63c032acbcbcce663cb1050375e678dff56"
if [ -f "$F" ]; then echo "011_ALREADY_PRESENT"; exit 0; fi
mkdir -p docs
cat > "$F.new" <<'M1INNER'
# OMNIA Module Builder - design (Phase 98, bootstrap step 3, 2026-12-27)

Extends the completed steps 1-2 (repair agent, test-writer). Assisted
scenario: the tool DRAFTS a new module skeleton; the maintainer
reviews; nothing reaches master without the full cycle (new-module
tests -> FULL suite -> receipt -> human gate), exactly as in steps
1-2.

## 1. What the tool does

    python tools/module_builder.py --spec <spec.json> --allowed-scope <paths>

- Input: a JSON spec (module path, docstring, function names, argument
  names/type hints, return type hint) - the maintainer writes the
  spec; the tool never invents behavior.
- Output: a DRAFT module (<path> must be a NEW file) containing typed
  function stubs that raise NotImplementedError, plus a DRAFT test
  file asserting each stub raises.
- Verdict DRAFT_PENDING_HUMAN_REVIEW; 0600 receipt in
  ~/uaee_inventory (OMNIA_RECEIPT_DIR honored for tests).

## 2. Fail-closed rules

- Missing/malformed spec, or path outside the declared allowed scope:
  rejected with a receipt, exit 2.
- Refuses to overwrite an existing module or test file.
- Refuses a spec whose target path escapes the repo (no .. and no
  absolute paths).
- Never executes generated code beyond the stub-raise test.

## 3. Honesty boundaries

- The tool claims no correctness: stubs are scaffolding, not features.
- Behavior is always written or approved by the maintainer; the
  builder only removes boilerplate.
- One controlled demo recorded in the ROADMAP (next free section);
  adoption is a maintainer decision via a queue step, BCP gate
  (full pytest) applies before master.
- R2 remains open.
M1INNER
echo "$D_SHA  $F.new" | sha256sum -c - >/dev/null 2>&1 || { echo "011_CHECKSUM_FAIL_NO_MV"; rm -f "$F.new"; exit 1; }
mv "$F.new" "$F"
echo "011_APPLIED"
