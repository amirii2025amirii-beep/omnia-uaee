#!/usr/bin/env bash
# 055 (self-contained): Phase 94M Phase 2 - legacy tree disposition.
# Gated artifacts:
#   docs/OMNIA_LEGACY_TREE_DISPOSITION_20261229.md (NEW decision doc):
#     legacy jarvis/ tree (34 modules) DEPRECATED as a development
#     surface, KEPT byte-for-byte; gradual test merge planned (056).
#     Evidence recorded: ZERO runtime coupling (no non-test import of
#     jarvis.* anywhere in omnia_dev_engine/tools/automation), legacy
#     tests = 18 files / 170 tests / 1 mock, all passing.
#   18 jarvis-legacy test files: 3-line DEPRECATED comment marker
#     prepended (additive comments ONLY; no behavior/import/test-count
#     change). Batch applied by an embedded fail-closed python gate:
#     all 18 files OLD-checksum-gated and all 18 .new files
#     NEW-checksum-gated BEFORE any mv; on any failure every .new is
#     removed and nothing is moved.
# Post-apply invariant gate: jarvis-legacy must remain 18 files / 170
# tests and the total 138 files / 946 tests / 11 mocks.
# Fail-closed, idempotent, partial-state guard like 042-054.
# Constants embedded (94N-fix).
D="docs/OMNIA_LEGACY_TREE_DISPOSITION_20261229.md"
D_SHA="13124f26e081ce18f11af016a916f425f303e87af433c03e6ade37e89b03f8a1"
if [ -f "$D" ] && echo "$D_SHA  $D" | sha256sum -c - >/dev/null 2>&1; then
  if grep -rq "^# DEPRECATED (OMNIA queue step 055" tests/test_action_registry_v1.py tests/test_agent_identity_registry_v1.py tests/test_agents.py tests/test_claim_engine_v1.py tests/test_cognitive_orchestrator.py tests/test_evidence_engine.py tests/test_evidence_evaluator_v1_1.py tests/test_execution_engine.py tests/test_intelligence_fusion.py tests/test_intelligence_router.py tests/test_multi_model_engine.py tests/test_policy_tools.py tests/test_source_registry_v1.py tests/test_states.py tests/test_store_orchestrator.py tests/test_task_registry_v1.py tests/test_trust_entity_schemas.py tests/test_universal_records.py; then
    echo "055_ALREADY_PRESENT"; exit 0
  fi
  echo "055_PARTIAL_STATE_FAIL_STOP"; exit 1
fi
for f in tests/test_action_registry_v1.py tests/test_agent_identity_registry_v1.py tests/test_agents.py tests/test_claim_engine_v1.py tests/test_cognitive_orchestrator.py tests/test_evidence_engine.py tests/test_evidence_evaluator_v1_1.py tests/test_execution_engine.py tests/test_intelligence_fusion.py tests/test_intelligence_router.py tests/test_multi_model_engine.py tests/test_policy_tools.py tests/test_source_registry_v1.py tests/test_states.py tests/test_store_orchestrator.py tests/test_task_registry_v1.py tests/test_trust_entity_schemas.py tests/test_universal_records.py; do
  if grep -q "^# DEPRECATED (OMNIA queue step 055" "$f" 2>/dev/null; then echo "055_PARTIAL_STATE_FAIL_STOP"; exit 1; fi
done
python3 - <<'P55FIX'
import hashlib, os, sys
ROWS = """
2201e5d36dd48d85a8425ccdeddc00d20e8f5b9e5a5d44dea8795a4492a9873f tests/test_action_registry_v1.py c031397974231a5fdba1fce72abf8f353854c8e65d864d36ad2f92fc68a8b761
978234fc0eff07eea1f8b6622b43308e017f0a85f76e835e7b778dec21a96385 tests/test_agent_identity_registry_v1.py 5718098cf4c3a2c57d59264ee0b07d4c1eccf94510ac1d43f9106fee2b984100
318cd4672c3154819c6fd55739b1c79ab4fad1c0bd1162d23d101fb09133202e tests/test_agents.py e09feefc0f5b4e7c1b65fe81db4230a067773c9017a8d5b92951c31a9cd21782
33fa12442b62684ee126509d14139156b444ae533231e667300441c899ee702d tests/test_claim_engine_v1.py e5e457d33053c9a4e734c2e93414cc63533963d09dfe74611dcaff7dd2cc7c70
71b4ce41aba469366aff292ca146e2c9f2b1173a74d835f841725f6921bc78df tests/test_cognitive_orchestrator.py e215adc809c5543408e92cd8d1f40c8fe2b3d706e3ec3eedf6da7c24a58c7a57
2b950ed04b1d6eb4dc8281b364f3cb7ed5cc0dfdc2cbf6b7b4b8684e13d569bc tests/test_evidence_engine.py 63182d16b370f42e5c3245f62a4844a1d7946add92eeafe274c2671ad27cbbff
5e6be22ce5230f8f0849049967cba7732a410a74f7900616aac81c77c07450f6 tests/test_evidence_evaluator_v1_1.py f4ddc9e7f7ee17be57dfc81538508df79fe587769b6833ddec27c5d6424653a2
7763bd08b6eeb643add3058852528000658c4018e102bb81bd8143c8992037a7 tests/test_execution_engine.py 149935701e47a87b7db71279d8d5a3e695a8be632be46612d7bbcd3a9e59abec
2e7d2105b1f6b07b157b9ac77292ce0fe435ed99b5736f2b5e43b149f46abdd7 tests/test_intelligence_fusion.py 113db5680d55a9c5194ddc347e93a79f7318ed27cef8d9bfe1e7af6dabb68c74
fb194b8b6044272fb823f900a22c723be27e8157e704a68c374fa717a99705cd tests/test_intelligence_router.py 51829ed87a14f21c16707a829a32fce674a86d3021d88a9bdefda319e6ea2020
8c0e43e47e800955865054b456b1a2dc3d2f5b20e8ead79f2fc34c23022003c4 tests/test_multi_model_engine.py a437e29ef0fc25eafb42a88e614d10eda00262de85cc9d70b04fb52cf065a07e
64adcc9a60d43ed0185acd483647cd639403bc1932583f9e1dccebafd1cc382b tests/test_policy_tools.py 389e9ae0af9e0e92e66833c0a9d39380ce39b9d47effaeef8cd7aa2b7d00c041
07804e2e576f99a200ba675af61c61205571b3937fa63b6b356b3d86eacbc71b tests/test_source_registry_v1.py 933b6b811e2b7d861ec6a50e2bf24048b5876b2f59f5e98cdf5b536caaba7f95
95c57f10575da3d835faf51859c6aae7afac4046e7988845b45d47b85c218774 tests/test_states.py eda93b789b0da9e132ec6a47f5462e242608480e4557237b6a7ec43aeae6634e
58bb3284066570a3d48f2fd6f0a7f44b3d2e0dbf12ab48275fc6ea6435c30d99 tests/test_store_orchestrator.py e32bf2d8208ffeff4e754a24ba0dd736bdbaca7058c7f27a0de6022255a9df7c
b637ed584ac31ac9a38727b44906aa2ede953bdc0face7b96db2cc327e0279b0 tests/test_task_registry_v1.py e347430ff209c7ba13879d8e94e7e24e69d4d0a99e5f1d5514f9b6b3d81d1166
11a9ae98f08a15cc8c4252204b2caafbc77a2240ace9725d72cf8857b5826ea3 tests/test_trust_entity_schemas.py 8ba2c2888be3e61bf400d7a999a8f531a71d1fc97f8eb7f690a7caf1aa8ce71c
eebd6d0db61456fd89a3e2f432fc951fdc0b5fc00d4f9753b8b3c012640a3e08 tests/test_universal_records.py 9bf84312377ad28698d995f8b0d8dc91b553ca9fef8edb12fb46b47441f37bee
""".strip().splitlines()
MARKER = """# DEPRECATED (OMNIA queue step 055, Phase 94M Phase 2, 2026-12-29):
# jarvis-legacy tree test - kept as-is per docs/OMNIA_LEGACY_TREE_DISPOSITION_20261229.md.
# Gradual merge into omnia_dev_engine is planned (queue step 056). Do NOT extend this file.
"""
todo = []
for line in ROWS:
    old, path, new = line.split()
    if not os.path.isfile(path):
        print("055_FILE_MISSING:%s" % path); sys.exit(1)
    src = open(path, encoding="utf-8").read()
    if src.startswith("# DEPRECATED (OMNIA queue step 055"):
        print("055_ALREADY_MARKED:%s" % path); sys.exit(1)
    if hashlib.sha256(src.encode()).hexdigest() != old:
        print("055_PRE_GATE_FAIL:%s" % path); sys.exit(1)
    new_src = MARKER + src
    if hashlib.sha256(new_src.encode()).hexdigest() != new:
        print("055_BUILD_FAIL:%s" % path); sys.exit(1)
    todo.append((path, new_src, new))
# all 18 gated BEFORE any mv
for path, new_src, expected in todo:
    with open(path + ".new", "w", encoding="utf-8") as fh:
        fh.write(new_src)
    if hashlib.sha256(open(path + ".new", "rb").read()).hexdigest() != expected:
        print("055_NEW_GATE_FAIL:%s" % path)
        for p2, _s, _e in todo:
            if os.path.exists(p2 + ".new"): os.remove(p2 + ".new")
        sys.exit(1)
for path, _s, _e in todo:
    os.replace(path + ".new", path)
print("055_MARKERS_OK:18")
P55FIX
[ $? -eq 0 ] || { echo "055_MARKER_BATCH_FAIL"; exit 1; }
for f in tests/test_action_registry_v1.py tests/test_agent_identity_registry_v1.py tests/test_agents.py tests/test_claim_engine_v1.py tests/test_cognitive_orchestrator.py tests/test_evidence_engine.py tests/test_evidence_evaluator_v1_1.py tests/test_execution_engine.py tests/test_intelligence_fusion.py tests/test_intelligence_router.py tests/test_multi_model_engine.py tests/test_policy_tools.py tests/test_source_registry_v1.py tests/test_states.py tests/test_store_orchestrator.py tests/test_task_registry_v1.py tests/test_trust_entity_schemas.py tests/test_universal_records.py; do
  head -1 "$f" | grep -q "^# DEPRECATED (OMNIA queue step 055" || { echo "055_MARKER_MISSING:$f"; exit 1; }
done
echo "055_MARKERS_VERIFIED:18"
cat > "$D.new" <<'P55DOC'
# OMNIA Legacy Tree Disposition (Phase 94M - Phase 2)

Date: 2026-12-29. Snapshot anchor: repo state `8bc7920`
(`omnia-v0.6-95c-independent-node-keys`), BEFORE queue step 055's own changes.

## Decision (recorded, not merely proposed)

The legacy `jarvis/` tree (34 Python modules) is DEPRECATED as a
development surface but KEPT as-is, byte-for-byte, together with its 18
top-level test files (170 tests). The gradual merge of those tests into
the `omnia_dev_engine` suite is planned as queue step 056; nothing is
deleted in this step.

## OBSERVED evidence this decision is based on (reproducible at 8bc7920)

1. ZERO runtime coupling: no non-test file under `omnia_dev_engine/`,
   `tools/`, or `automation/` imports `jarvis.*` (grep-verified; count
   of importing files = 0). The legacy tree is reachable ONLY from its
   own tests - it is not on any production path.
2. Inventory (tools/test_inventory.py, at 8bc7920): 138 files / 946
   tests / 11 mock call sites total; jarvis-legacy namespace = 18 files
   / 170 tests / 1 mock call site (tests/test_evidence_evaluator_v1_1.py).
3. The 170 legacy tests currently pass as part of the suite; they are
   not failing, not skipped, not mocked out (1 mock call site total).

## What step 055 changes (and what it deliberately does NOT)

- DOES: prepend a 3-line DEPRECATED comment marker to each of the 18
  legacy test files; add this document. Purely additive comments - no
  behavior, no imports, no test-count change (verified by the in-script
  inventory gate: jarvis-legacy must remain 18 files / 170 tests and the
  total must remain 138 files / 946 tests).
- DOES NOT: touch the `jarvis/` modules themselves; delete or skip any
  test; change any namespace classification; decide the file-level merge
  order (that is step 056's scoping).

## Honesty boundary

"Deprecated" here means exactly: development and extension stop, the
marker and this document say so, and merge work is planned. It does NOT
mean the tests are invalid evidence today - they still exercise the
legacy tree for real at every suite run.

R2 stays open.
P55DOC
echo "$D_SHA  $D.new" | sha256sum -c - >/dev/null 2>&1 || { echo "055_DOC_CHECKSUM_FAIL_NO_MV"; rm -f "$D.new"; exit 1; }
mv "$D.new" "$D"
python tools/test_inventory.py | python3 -c "
import json, sys
d = json.load(sys.stdin)
t = d['totals']
leg = [e for e in d['entries'] if e['namespace'] == 'jarvis-legacy']
ok = (len(leg) == 18 and sum(e['tests'] for e in leg) == 170
      and t['files'] == 138 and t['tests'] == 946 and t['mock_call_sites'] == 11)
if not ok:
    print('055_INVARIANT_FAIL: legacy=%d/%d total=%d/%d/%d' % (
        len(leg), sum(e['tests'] for e in leg), t['files'], t['tests'], t['mock_call_sites']))
    sys.exit(1)
print('055_INVARIANT_OK: legacy 18/170 preserved; total 138/946/11')
" || { echo "055_INVARIANT_GATE_FAIL"; exit 1; }
echo "055_DOC_OK"
echo "055_APPLIED"
