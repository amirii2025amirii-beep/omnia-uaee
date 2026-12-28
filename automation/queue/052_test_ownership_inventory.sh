#!/usr/bin/env bash
# 052 (self-contained): Phase 94M Phase 1 - grounded test-ownership
# inventory. THREE gated artifacts, all NEW files (no OLD state exists):
#   tools/test_inventory.py - AST inventory scanner (OBSERVED only):
#     two roots (tests/ + omnia_dev_engine/**/test_*.py), per-file
#     namespace (package-internal | current | jarvis-legacy |
#     tools-setup | subprocess | other), AST test count, mock call-site
#     count; deterministic; --markdown / JSON modes; fail-closed on
#     unknown arg. NO module under test is changed.
#   tests/test_test_inventory.py - 5 contract tests (coverage of
#     tests/test_*.py exactly once, required fields, closed namespace
#     set, independent AST recount, known-owner samples).
#   docs/OMNIA_TEST_OWNERSHIP_INVENTORY_20261229.md - snapshot anchored
#     at repo state dc75b6c (136 files / 936 tests / 11 mock call
#     sites); post-052 expectation documented (137/941/11); legacy-tree
#     fate explicitly left open; earlier mock-heavy estimates corrected.
# Checksum-gated (all three), fail-closed, idempotent, partial-state
# guard like 042-051; all three .new files written AND gated before any
# mv. Constants embedded (94N-fix).
TOOL="tools/test_inventory.py"
T="tests/test_test_inventory.py"
D="docs/OMNIA_TEST_OWNERSHIP_INVENTORY_20261229.md"
TOOL_SHA="90fec3378b80be2448e2ce3e45869f34583176f6790c7f50fefd3f55f6677385"
T_SHA="8e8bd81f1476c3e34ba467408564e0ec79d82528297405c60bfb8724f74c8053"
D_SHA="ae9120b890cd800c3c2a6e20386d3f51238ba1ef3fd8a1b30cddcaf4549a9089"
if [ -f "$TOOL" ] && [ -f "$T" ] && [ -f "$D" ] && echo "$TOOL_SHA  $TOOL" | sha256sum -c - >/dev/null 2>&1 && echo "$T_SHA  $T" | sha256sum -c - >/dev/null 2>&1 && echo "$D_SHA  $D" | sha256sum -c - >/dev/null 2>&1; then echo "052_ALREADY_PRESENT"; exit 0; fi
if [ -f "$TOOL" ] || [ -f "$T" ] || [ -f "$D" ]; then echo "052_PARTIAL_STATE_FAIL_STOP"; exit 1; fi
cat > "$TOOL.new" <<'P52TOOL'
#!/usr/bin/env python3
"""Phase 94M Phase 1: grounded test-ownership inventory (OBSERVED only).

Scans every test file in the repository from two roots:

  1. tests/                         -> top-level test suite
  2. omnia_dev_engine/**/test_*.py  -> package-internal tests
     (trust_core_v1/tests, v3*/v3_2/v3_3/v3_4_tests, generated_tests)

For each file it reports, using ONLY the AST import graph (no judgment
about "groundedness depth" - that is a later phase):

  - path            : repo-relative path
  - namespace       : one of
        package-internal  (lives under omnia_dev_engine/)
        current           (imports omnia_dev_engine.*)
        jarvis-legacy     (imports the legacy jarvis.* tree)
        tools-setup       (imports tools/*.py or setup_omnia directly)
        subprocess        (tests a script/CLI by spawning it)
        other             (no recognizable owner)
  - tests           : number of collected-style test functions
                      (AST FunctionDef starting with "test"; this matched
                      `pytest --collect-only` file-by-file on the whole
                      tree when the tool was written)
  - mock_call_sites : regex count of mock.patch / Mock( / MagicMock( /
                      monkeypatch. call sites

Output is deterministic (sorted by path). Modes:
  python tools/test_inventory.py              # JSON to stdout
  python tools/test_inventory.py --markdown   # Markdown table + totals

Honesty boundary: this inventory proves ownership by import graph and
counts only. It does NOT measure how deeply each test exercises real
behavior; it is the factual baseline that Phase 94M decisions
(keep / deprecate / merge the legacy jarvis tree) will be made from.
"""
from __future__ import annotations

import ast
import json
import os
import re
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(REPO_ROOT, "tests")
PKG_DIR = os.path.join(REPO_ROOT, "omnia_dev_engine")

NAMESPACE_PACKAGE_INTERNAL = "package-internal"
NAMESPACE_CURRENT = "current"
NAMESPACE_JARVIS_LEGACY = "jarvis-legacy"
NAMESPACE_TOOLS_SETUP = "tools-setup"
NAMESPACE_SUBPROCESS = "subprocess"
NAMESPACE_OTHER = "other"

ALLOWED_NAMESPACES = (
    NAMESPACE_PACKAGE_INTERNAL,
    NAMESPACE_CURRENT,
    NAMESPACE_JARVIS_LEGACY,
    NAMESPACE_TOOLS_SETUP,
    NAMESPACE_SUBPROCESS,
    NAMESPACE_OTHER,
)

_MOCK_RE = re.compile(r"mock\.patch|Mock\(|MagicMock\(|monkeypatch\.")


def _top_level_modules(tree: ast.AST) -> set:
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                mods.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module.split(".")[0])
    return mods


def classify(rel_path: str, mods: set, src: str) -> str:
    if rel_path.startswith("omnia_dev_engine/"):
        return NAMESPACE_PACKAGE_INTERNAL
    if "omnia_dev_engine" in mods:
        return NAMESPACE_CURRENT
    if "jarvis" in mods:
        return NAMESPACE_JARVIS_LEGACY
    if "setup_omnia" in mods or "tools" in mods:
        return NAMESPACE_TOOLS_SETUP
    if "subprocess" in mods or "sys.executable" in src:
        return NAMESPACE_SUBPROCESS
    return NAMESPACE_OTHER


def scan_file(path: str) -> dict:
    rel = os.path.relpath(path, REPO_ROOT)
    with open(path, "r", encoding="utf-8") as fh:
        src = fh.read()
    tree = ast.parse(src)
    mods = _top_level_modules(tree)
    n_tests = sum(
        1
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test")
    )
    return {
        "path": rel,
        "namespace": classify(rel, mods, src),
        "tests": n_tests,
        "mock_call_sites": len(_MOCK_RE.findall(src)),
    }


def _test_files():
    files = []
    if os.path.isdir(TESTS_DIR):
        for name in sorted(os.listdir(TESTS_DIR)):
            if name.startswith("test_") and name.endswith(".py"):
                files.append(os.path.join(TESTS_DIR, name))
    if os.path.isdir(PKG_DIR):
        for base, _dirs, names in os.walk(PKG_DIR):
            for name in sorted(names):
                if name.startswith("test_") and name.endswith(".py"):
                    files.append(os.path.join(base, name))
    return sorted(files)


def inventory() -> list:
    return [scan_file(p) for p in _test_files()]


def totals(entries: list) -> dict:
    by_ns = {}
    for ns in ALLOWED_NAMESPACES:
        rows = [e for e in entries if e["namespace"] == ns]
        if rows:
            by_ns[ns] = {
                "files": len(rows),
                "tests": sum(e["tests"] for e in rows),
                "mock_call_sites": sum(e["mock_call_sites"] for e in rows),
            }
    return {
        "files": len(entries),
        "tests": sum(e["tests"] for e in entries),
        "mock_call_sites": sum(e["mock_call_sites"] for e in entries),
        "by_namespace": by_ns,
    }


def to_markdown(entries: list) -> str:
    t = totals(entries)
    lines = [
        "| path | namespace | tests | mock_call_sites |",
        "|---|---|---:|---:|",
    ]
    for e in entries:
        lines.append(
            "| %s | %s | %d | %d |" % (
                e["path"], e["namespace"], e["tests"], e["mock_call_sites"])
        )
    lines.append("")
    lines.append("TOTAL: %d files, %d tests, %d mock call sites" % (
        t["files"], t["tests"], t["mock_call_sites"]))
    for ns in sorted(t["by_namespace"]):
        row = t["by_namespace"][ns]
        lines.append("  %s: %d files, %d tests, %d mock call sites" % (
            ns, row["files"], row["tests"], row["mock_call_sites"]))
    return "\n".join(lines)


def main(argv: list) -> int:
    args = list(argv)
    as_json = True
    if args and args[0] == "--markdown":
        as_json = False
        args = args[1:]
    if args:
        sys.stderr.write("UNKNOWN_ARG:%s\n" % args[0])
        return 2
    entries = inventory()
    if as_json:
        print(json.dumps(
            {"totals": totals(entries), "entries": entries},
            indent=2, sort_keys=False))
    else:
        print(to_markdown(entries))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
P52TOOL
echo "90fec3378b80be2448e2ce3e45869f34583176f6790c7f50fefd3f55f6677385  tools/test_inventory.py.new" | sha256sum -c - >/dev/null 2>&1 || { echo "052_TOOL_CHECKSUM_FAIL_NO_MV"; rm -f "$TOOL.new" "$T.new" "$D.new"; exit 1; }
cat > "$T.new" <<'P52TST'
"""Queue step 052: tests for tools/test_inventory.py (Phase 94M Phase 1).

Additive test-only artifact. The inventory tool must stay a faithful,
deterministic OBSERVED-only scanner: every top-level tests/test_*.py file
appears exactly once, test counts are re-derived independently via AST,
namespaces come from a closed set, and known-owner sample files classify
as expected. No hardcoded totals: the suite grows, the inventory grows.
"""
from __future__ import annotations

import ast
import importlib.util
import os
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL_PATH = os.path.join(REPO_ROOT, "tools", "test_inventory.py")
TESTS_DIR = os.path.join(REPO_ROOT, "tests")

REQUIRED_FIELDS = ("path", "namespace", "tests", "mock_call_sites")


def _load_tool():
    spec = importlib.util.spec_from_file_location("test_inventory", TOOL_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestInventoryToolTests(unittest.TestCase):
    """Contract tests for the Phase 94M Phase 1 inventory tool."""

    @classmethod
    def setUpClass(cls):
        cls.tool = _load_tool()
        cls.entries = cls.tool.inventory()

    def test_every_top_level_test_file_appears_exactly_once(self) -> None:
        on_disk = sorted(
            name for name in os.listdir(TESTS_DIR)
            if name.startswith("test_") and name.endswith(".py")
        )
        in_inv = sorted(
            os.path.basename(e["path"]) for e in self.entries
            if e["namespace"] != self.tool.NAMESPACE_PACKAGE_INTERNAL
        )
        self.assertEqual(in_inv, on_disk)

    def test_every_entry_has_required_fields_and_types(self) -> None:
        for entry in self.entries:
            for field in REQUIRED_FIELDS:
                self.assertIn(field, entry)
            self.assertIsInstance(entry["tests"], int)
            self.assertIsInstance(entry["mock_call_sites"], int)
            self.assertGreaterEqual(entry["tests"], 0)
            self.assertTrue(entry["path"].endswith(".py"))

    def test_namespaces_come_from_the_closed_set(self) -> None:
        for entry in self.entries:
            self.assertIn(entry["namespace"], self.tool.ALLOWED_NAMESPACES)

    def test_test_counts_match_independent_ast_recount(self) -> None:
        for entry in self.entries:
            path = os.path.join(REPO_ROOT, entry["path"])
            tree = ast.parse(open(path, encoding="utf-8").read())
            recount = sum(
                1 for node in ast.walk(tree)
                if isinstance(node, ast.FunctionDef)
                and node.name.startswith("test")
            )
            self.assertEqual(
                entry["tests"], recount,
                "count drift in %s" % entry["path"])

    def test_known_owner_samples_classify_correctly(self) -> None:
        by_name = {
            os.path.basename(e["path"]): e for e in self.entries
        }
        self.assertEqual(
            by_name["test_action_registry_v1.py"]["namespace"],
            self.tool.NAMESPACE_JARVIS_LEGACY)
        self.assertEqual(
            by_name["test_workflow_engine.py"]["namespace"],
            self.tool.NAMESPACE_CURRENT)
        self.assertEqual(
            by_name["test_governance_audit.py"]["namespace"],
            self.tool.NAMESPACE_SUBPROCESS)


if __name__ == "__main__":
    unittest.main(verbosity=2)
P52TST
echo "8e8bd81f1476c3e34ba467408564e0ec79d82528297405c60bfb8724f74c8053  tests/test_test_inventory.py.new" | sha256sum -c - >/dev/null 2>&1 || { echo "052_TEST_CHECKSUM_FAIL_NO_MV"; rm -f "$TOOL.new" "$T.new" "$D.new"; exit 1; }
cat > "$D.new" <<'P52DOC'
# OMNIA Test Ownership Inventory (Phase 94M — Phase 1)

Date: 2026-12-29. Snapshot anchor: repo state `dc75b6c`
(`omnia-v0.6-95b-three-node-relay`), BEFORE queue step 052's own files.

## Scope and honesty boundary

This document records what is OBSERVED from the import graph and the AST
of every test file. It does NOT measure how deeply each test exercises
real behavior ("groundedness depth" is a later phase), and it does NOT
decide the fate of the legacy `jarvis/` tree — that decision is
deliberately left open. Everything below is reproducible on-device:

    python tools/test_inventory.py --markdown   # must match the table below
    python tools/test_inventory.py              # same data as JSON

Self-reference note: after queue step 052 is applied, its own test file
(`tests/test_test_inventory.py`, 5 tests) enters the inventory. Expected
post-052 totals: 137 files, 941 tests, 11 mock call sites. Any other
delta means the tree changed underneath this snapshot.

## Method

- Roots scanned: `tests/` (104 files) and package-internal
  `omnia_dev_engine/**/test_*.py` (32 files) = 136 files total.
- Test counts: AST `FunctionDef` starting with `test`. This was verified
  file-by-file against `pytest --collect-only` on the whole tree: zero
  per-file mismatches; 846 (tests/) + 90 (package-internal) = 936,
  exactly the on-device suite result at `dc75b6c`
  (936 passed + 13 subtests; subtests are reported separately by
  pytest-subtests and are not items here).
- Namespace classification (first match wins):
  `package-internal` (path under `omnia_dev_engine/`), `current`
  (imports `omnia_dev_engine.*`), `jarvis-legacy` (imports `jarvis.*`),
  `tools-setup` (imports `tools/*.py` or `setup_omnia`), `subprocess`
  (spawns a script/CLI), `other`.
- Mock census: regex count of `mock.patch` / `Mock(` / `MagicMock(` /
  `monkeypatch.` call sites.

## Headline findings (OBSERVED)

1. TWO module trees are under test: the current `omnia_dev_engine` tree
   (77 top-level files / 640 tests + all 32 package-internal files /
   90 tests) and the legacy `jarvis` tree (18 files / 170 tests).
   The fate of the legacy tree is the main open 94M decision.
2. The suite is almost entirely mock-free: 11 mock call sites across
   136 files (8 in `tests/test_signing_key_policy.py` — env/path
   patching; 2 in `tests/test_setup_omnia.py` — `builtins.__import__`
   gate; 1 in `tests/test_evidence_evaluator_v1_1.py`). Package-internal
   tests: zero mocks. Earlier informal estimates naming
   multi_model_engine / execution_engine / cognitive_orchestrator as
   mock-heavy were WRONG and are corrected here.
3. 7 top-level files (31 tests) exercise real scripts by spawning them
   (`subprocess`): the tools/* CLIs and the cloud gateway. These have
   the highest execution groundedness in the current snapshot.
4. Subprocess/tooling classification of the earlier scan is confirmed:
   18 `jarvis-legacy` + 2 `tools-setup` + 7 `subprocess` = 27 top-level
   test files whose owner is NOT the current `omnia_dev_engine` tree.

## Answers to the maintainer's five scoping questions (baseline only)

1. Owner of each test/module: the import-graph table below — this is
   exactly what "ownership" means at Phase-1 depth.
2. Which tests touch executable capabilities: at minimum the 31
   subprocess tests (they run real CLIs); deeper capability mapping is
   the next phase's work.
3. Mock/synthetic-only tests: the census says essentially none; the
   risk of mock-only false PASS is currently low BY THIS MEASURE.
4. Implementation-independent checking: not yet measured; requires
   mutation-style analysis (later phase).
5. Evidence against false PASS: not yet measurable from this inventory;
   recorded as an explicit open item, not claimed.

## Full inventory (tool output, verbatim)

| path | namespace | tests | mock_call_sites |
|---|---|---:|---:|
| omnia_dev_engine/generated_tests/test_omnia_capability_registry.py | package-internal | 1 | 0 |
| omnia_dev_engine/trust_core_v1/tests/test_attestation_contract_v2.py | package-internal | 12 | 0 |
| omnia_dev_engine/trust_core_v1/tests/test_layer5_external_attestation.py | package-internal | 5 | 0 |
| omnia_dev_engine/trust_core_v1/tests/test_phase0_phase1_model.py | package-internal | 3 | 0 |
| omnia_dev_engine/trust_core_v1/tests/test_phase10_phase11_dep_validator.py | package-internal | 2 | 0 |
| omnia_dev_engine/trust_core_v1/tests/test_phase12_phase13_temporal_contradiction.py | package-internal | 2 | 0 |
| omnia_dev_engine/trust_core_v1/tests/test_phase14_phase15_policy_auth.py | package-internal | 1 | 0 |
| omnia_dev_engine/trust_core_v1/tests/test_phase16_phase17_receipt_horizon.py | package-internal | 2 | 0 |
| omnia_dev_engine/trust_core_v1/tests/test_phase18_phase19_obs_integration.py | package-internal | 1 | 0 |
| omnia_dev_engine/trust_core_v1/tests/test_phase20_evaluation_negative.py | package-internal | 10 | 0 |
| omnia_dev_engine/trust_core_v1/tests/test_phase21_kg_feedback_foundation.py | package-internal | 1 | 0 |
| omnia_dev_engine/trust_core_v1/tests/test_phase22_meta_learning.py | package-internal | 1 | 0 |
| omnia_dev_engine/trust_core_v1/tests/test_phase23_research_swarm.py | package-internal | 1 | 0 |
| omnia_dev_engine/trust_core_v1/tests/test_phase24_mcp_registry.py | package-internal | 1 | 0 |
| omnia_dev_engine/trust_core_v1/tests/test_phase25_personal_org_brain.py | package-internal | 1 | 0 |
| omnia_dev_engine/trust_core_v1/tests/test_phase26_autonomous_benchmarking.py | package-internal | 1 | 0 |
| omnia_dev_engine/trust_core_v1/tests/test_phase27_intelligence_mesh.py | package-internal | 1 | 0 |
| omnia_dev_engine/trust_core_v1/tests/test_phase28_cross_session_continuity.py | package-internal | 1 | 0 |
| omnia_dev_engine/trust_core_v1/tests/test_phase29_edge_regressions.py | package-internal | 5 | 0 |
| omnia_dev_engine/trust_core_v1/tests/test_phase2_phase3_registry.py | package-internal | 2 | 0 |
| omnia_dev_engine/trust_core_v1/tests/test_phase4_phase5_registry.py | package-internal | 2 | 0 |
| omnia_dev_engine/trust_core_v1/tests/test_phase6_phase7_claims_evidence.py | package-internal | 2 | 0 |
| omnia_dev_engine/trust_core_v1/tests/test_phase8_phase9_provenance_graph.py | package-internal | 2 | 0 |
| omnia_dev_engine/v3_2_tests/test_engine_v3_2.py | package-internal | 6 | 0 |
| omnia_dev_engine/v3_3_tests/test_omnia_architecture_parser.py | package-internal | 2 | 0 |
| omnia_dev_engine/v3_3_tests/test_omnia_dependency_planner.py | package-internal | 2 | 0 |
| omnia_dev_engine/v3_4_tests/test_v3_4.py | package-internal | 8 | 0 |
| omnia_dev_engine/v3_4_tests/test_v3_4_independent_verifier.py | package-internal | 4 | 0 |
| omnia_dev_engine/v3_4_tests/test_v3_4_pipeline.py | package-internal | 2 | 0 |
| omnia_dev_engine/v3_4_tests/test_v3_4_registry_reporter.py | package-internal | 4 | 0 |
| omnia_dev_engine/v3_tests/test_omnia_build_registry.py | package-internal | 1 | 0 |
| omnia_dev_engine/v3_tests/test_omnia_build_reporter.py | package-internal | 1 | 0 |
| tests/test_action_registry_v1.py | jarvis-legacy | 16 | 0 |
| tests/test_agent_identity_registry_v1.py | jarvis-legacy | 15 | 0 |
| tests/test_agent_orchestrator.py | current | 18 | 0 |
| tests/test_agent_registry.py | current | 9 | 0 |
| tests/test_agents.py | jarvis-legacy | 3 | 0 |
| tests/test_approval_ceremony.py | current | 8 | 0 |
| tests/test_approval_identity.py | current | 10 | 0 |
| tests/test_attestation_policy_auth_flow.py | current | 0 | 0 |
| tests/test_autopilot.py | current | 10 | 0 |
| tests/test_chain_integrity.py | current | 3 | 0 |
| tests/test_claim_conflict_scanner.py | current | 9 | 0 |
| tests/test_claim_engine_v1.py | jarvis-legacy | 17 | 0 |
| tests/test_cloud_gateway.py | subprocess | 5 | 0 |
| tests/test_cognitive_orchestrator.py | jarvis-legacy | 8 | 0 |
| tests/test_collective_memory.py | current | 9 | 0 |
| tests/test_compensation.py | current | 16 | 0 |
| tests/test_compensation_real.py | current | 10 | 0 |
| tests/test_contradiction_detector.py | current | 8 | 0 |
| tests/test_coordinator_external_attestation.py | current | 0 | 0 |
| tests/test_cycle_engine.py | current | 9 | 0 |
| tests/test_demo_governed_flow_output.py | subprocess | 0 | 0 |
| tests/test_demo_repair_target.py | tools-setup | 2 | 0 |
| tests/test_dependency_graph.py | current | 7 | 0 |
| tests/test_design_drafter.py | subprocess | 7 | 0 |
| tests/test_duplicate_audit.py | current | 14 | 0 |
| tests/test_dynamic_allowlist.py | current | 9 | 0 |
| tests/test_evaluation_ledger.py | current | 5 | 0 |
| tests/test_evidence_bridge.py | current | 14 | 0 |
| tests/test_evidence_bridge_policy.py | current | 3 | 0 |
| tests/test_evidence_engine.py | jarvis-legacy | 9 | 0 |
| tests/test_evidence_evaluator_v1_1.py | jarvis-legacy | 8 | 1 |
| tests/test_evidence_graph.py | current | 10 | 0 |
| tests/test_evolution_memory.py | current | 15 | 0 |
| tests/test_execution_broker.py | current | 4 | 0 |
| tests/test_execution_engine.py | jarvis-legacy | 6 | 0 |
| tests/test_federation.py | current | 5 | 0 |
| tests/test_federation_envelope.py | current | 16 | 0 |
| tests/test_federation_self_evolution.py | current | 5 | 0 |
| tests/test_federation_three_node.py | current | 5 | 0 |
| tests/test_federation_transport.py | current | 16 | 0 |
| tests/test_frontier_director.py | current | 31 | 0 |
| tests/test_governance_audit.py | subprocess | 5 | 0 |
| tests/test_governance_proxy.py | current | 6 | 0 |
| tests/test_governance_report.py | current | 3 | 0 |
| tests/test_governed_planner.py | current | 11 | 0 |
| tests/test_http_envelope.py | current | 8 | 0 |
| tests/test_http_tools.py | current | 7 | 0 |
| tests/test_human_approval_flow.py | current | 3 | 0 |
| tests/test_independent_attestator.py | current | 14 | 0 |
| tests/test_independent_validator.py | current | 6 | 0 |
| tests/test_intelligence_fusion.py | jarvis-legacy | 11 | 0 |
| tests/test_intelligence_router.py | jarvis-legacy | 7 | 0 |
| tests/test_intent_ledger.py | current | 8 | 0 |
| tests/test_intent_projection_fix.py | current | 4 | 0 |
| tests/test_key_rotation.py | current | 10 | 0 |
| tests/test_keyring_adopt.py | current | 7 | 0 |
| tests/test_ledger_rehydration.py | current | 3 | 0 |
| tests/test_ledger_store.py | current | 4 | 0 |
| tests/test_lineage_auth_execution_binding.py | current | 0 | 0 |
| tests/test_live_external_execution_guard.py | current | 0 | 0 |
| tests/test_local_executor.py | current | 6 | 0 |
| tests/test_manifest_merge.py | current | 12 | 0 |
| tests/test_mcp_governance_bridge.py | current | 3 | 0 |
| tests/test_memory_links.py | current | 8 | 0 |
| tests/test_mission_memory.py | current | 7 | 0 |
| tests/test_model_fallback.py | current | 10 | 0 |
| tests/test_model_gateway.py | current | 4 | 0 |
| tests/test_model_provider.py | current | 9 | 0 |
| tests/test_module_builder.py | subprocess | 6 | 0 |
| tests/test_multi_model_engine.py | jarvis-legacy | 8 | 0 |
| tests/test_parallel_executor.py | current | 12 | 0 |
| tests/test_phase101_first_producer.py | current | 4 | 0 |
| tests/test_pipeline.py | current | 12 | 0 |
| tests/test_plan_executor.py | current | 12 | 0 |
| tests/test_plan_schema.py | current | 11 | 0 |
| tests/test_policy_persistence.py | current | 3 | 0 |
| tests/test_policy_tools.py | jarvis-legacy | 3 | 0 |
| tests/test_progress_ledger.py | current | 19 | 0 |
| tests/test_proof_carrying_receipts.py | current | 9 | 0 |
| tests/test_provenance.py | current | 10 | 0 |
| tests/test_provenance_lineage.py | current | 8 | 0 |
| tests/test_receipt_signing.py | current | 5 | 0 |
| tests/test_repair_loop.py | subprocess | 4 | 0 |
| tests/test_replanner.py | current | 12 | 0 |
| tests/test_replay_protection.py | current | 3 | 0 |
| tests/test_response_adapter.py | current | 5 | 0 |
| tests/test_response_diagnostics.py | current | 4 | 0 |
| tests/test_response_evaluator.py | current | 9 | 0 |
| tests/test_runtime_facade.py | current | 4 | 0 |
| tests/test_self_evolution.py | current | 12 | 0 |
| tests/test_self_evolution_runner.py | current | 7 | 0 |
| tests/test_setup_omnia.py | tools-setup | 3 | 2 |
| tests/test_signing_key_policy.py | current | 5 | 8 |
| tests/test_source_registry_v1.py | jarvis-legacy | 18 | 0 |
| tests/test_states.py | jarvis-legacy | 2 | 0 |
| tests/test_store_orchestrator.py | jarvis-legacy | 1 | 0 |
| tests/test_task_registry.py | current | 16 | 0 |
| tests/test_task_registry_v1.py | jarvis-legacy | 14 | 0 |
| tests/test_temporal_freshness.py | current | 9 | 0 |
| tests/test_test_writer.py | subprocess | 4 | 0 |
| tests/test_trust_entity_schemas.py | jarvis-legacy | 16 | 0 |
| tests/test_universal_records.py | jarvis-legacy | 8 | 0 |
| tests/test_verify_bundle.py | current | 6 | 0 |
| tests/test_workflow_engine.py | current | 12 | 0 |

TOTAL: 136 files, 936 tests, 11 mock call sites
  current: 77 files, 640 tests, 8 mock call sites
  jarvis-legacy: 18 files, 170 tests, 1 mock call sites
  package-internal: 32 files, 90 tests, 0 mock call sites
  subprocess: 7 files, 31 tests, 0 mock call sites
  tools-setup: 2 files, 5 tests, 2 mock call sites


## Reproduction recipe (on-device)

    cd "$HOME/JARVIS_INFINITY/jarvis-infinity-v0.5-OMNIA"
    python tools/test_inventory.py --markdown > /tmp/inv_now.md
    # at exactly repo state dc75b6c (i.e. with 052's three files removed
    # or before applying 052), diff /tmp/inv_now.md against the table
    # above: must be byte-identical.
    # after 052: totals must read 137 files / 941 tests / 11 mocks.

R2 stays open.
P52DOC
echo "ae9120b890cd800c3c2a6e20386d3f51238ba1ef3fd8a1b30cddcaf4549a9089  docs/OMNIA_TEST_OWNERSHIP_INVENTORY_20261229.md.new" | sha256sum -c - >/dev/null 2>&1 || { echo "052_DOC_CHECKSUM_FAIL_NO_MV"; rm -f "$TOOL.new" "$T.new" "$D.new"; exit 1; }
mv "$TOOL.new" "$TOOL"
mv "$T.new" "$T"
mv "$D.new" "$D"
echo "052_TOOL_OK"
echo "052_TESTS_OK"
echo "052_DOC_OK"
echo "052_APPLIED"
