#!/usr/bin/env bash
# 069 (self-contained): COGNITIVE STEP - THE FULLY SELF-DESIGNING LOOP.
# omnia_dev_engine/cognitive/cognitive_autoloop_v1.py removes the LAST
# manual input: the bindings themselves. 067 made the loop executable,
# 068 made it self-designing when driven from outside; now the loop
# calls its own designer:
#   for cycle in 1..N:
#     design = designer.design(genesis_ledger, registry, ...)  (068)
#     report = selfloop.run(bindings=design.to_bindings(), ..)(067)
#     design_ledger.record(design, DESIGN_APPLIED_OK / _FAILED)
#     # recorded outcomes change the ledger -> the NEXT design is
#     # automatically different; no human ever names a capability
# Everything downstream is the REAL stack: discover (5) -> plan ->
# generate -> verify -> execute (7) -> synthesize (6/v3_4) ->
# rediscover (5) -> evaluate -> record -> revise -> design(next).
# Failures are DATA at both levels: a failed cycle becomes
# DESIGN_APPLIED_FAILED in the design ledger AND excludes the failed
# capabilities from future designs through the designer's ledger
# analysis. run() takes NO bindings parameter at all.
# Deterministic: same ledgers + registry -> same design sha chain and
# outcomes. Fail-closed: geometry (workspace outside allowed_root) is
# a hard error; NO_VIABLE_CANDIDATES surfaces as DESIGN_FAILED:*.
# Artifacts:
#   omnia_dev_engine/cognitive/cognitive_autoloop_v1.py (8390 bytes, d81ad0c3)
#   tests/test_cognitive_autoloop_v1.py   (14 tests, 14221 bytes, 432a7957)
# Tests prove: 3-cycle autonomous run with ZERO manual bindings
# (exploration -> boom fails -> boom excluded -> recovery), design
# ledger records every decision with set outcome, designs_all_distinct,
# successful self-extension over designed bindings
# (generated.genesis_<id>_r0:*), deterministic design chain across
# fresh ledgers, DESIGN_FAILED:NO_VIABLE_CANDIDATES when every
# zero-arg candidate failed, explicit candidate pool restricts the
# world, REAL discovery packages mode end-to-end, validation hard
# errors (INVALID_CYCLES, INVALID_GENESIS_LEDGER,
# INVALID_DESIGN_LEDGER, WORKSPACE_OUTSIDE_ALLOWED_ROOT,
# ALLOWED_ROOT_MISSING, REPO_ROOT_MISSING).
# All .new files written AND checksum-gated BEFORE any mv; idempotent
# (069_ALREADY_PRESENT), partial-state guard like 042-068. Post-apply
# invariant gate: 159 files / 1153 tests / 11 mocks.
# Anchor: 659a899 (steps 042..068; 068 = cognitive_loop_designer_v1,
# the loop designs its own cycles from the ledger + registry).
D1="omnia_dev_engine/cognitive/cognitive_autoloop_v1.py"
D2="tests/test_cognitive_autoloop_v1.py"
D1_SHA="d81ad0c3d3c171ae3dfbad29a4448061e39cd803a54ca992f2c8fc75b7b27dab"
D2_SHA="432a795795262e8b3297f5523f0a8cd1441709447aa0e815fa0f60af393bdb48"
if [ -f "$D1" ] && [ -f "$D2" ] && echo "$D1_SHA  $D1" | sha256sum -c - >/dev/null 2>&1 && echo "$D2_SHA  $D2" | sha256sum -c - >/dev/null 2>&1; then echo "069_ALREADY_PRESENT"; exit 0; fi
rm -f "$D1.new" "$D2.new"
if [ -f "$D1" ] || [ -f "$D2" ] || [ -f "$D1.new" ] || [ -f "$D2.new" ]; then echo "069_PARTIAL_STATE_FAIL_STOP"; exit 1; fi
cat > "$D1.new" <<'P69MOD'
"""Cognitive autoloop v1 — the fully self-designing loop (queue step 069).

Step 067 made the loop EXECUTABLE (CognitiveSelfLoopV1); step 068 made the
loop SELF-DESIGNING when driven from outside (CognitiveLoopDesignerV1);
this step removes the last manual input: the BINDINGS themselves.

    CognitiveAutoLoopV1(repo_root).run(...)

    for cycle in 1..N:
        design  = designer.design(genesis_ledger, registry, ...)   # 068
        report  = selfloop.run(bindings=design.to_bindings(), ...)  # 067
        design_ledger.set_outcome(design, OK / FAILED)             # audit
        # the recorded outcomes change the ledger, so the NEXT design
        # is automatically different — no human ever names a capability

Everything downstream is the REAL stack: discover (5) -> plan -> generate
-> verify -> execute (7) -> synthesize (6/v3_4) -> rediscover (5) ->
evaluate -> record -> revise -> design(next). Failures are DATA at both
levels: a failed cycle becomes DESIGN_APPLIED_FAILED in the design
ledger AND excludes the failed capabilities from future designs through
the designer's ledger analysis.

- Zero manual bindings: run() takes NO bindings parameter at all.
- Deterministic: same ledgers + registry -> same designs, same sha
  chain, same outcomes.
- Fail-closed: geometry (workspace outside allowed_root) is a hard
  error; NO_VIABLE_CANDIDATES surfaces as a wrapped design error; every
  design decision is recorded before the next cycle reads it.
- Zero runtime coupling (jarvis untouched); own modules only.
"""


from __future__ import annotations

from pathlib import Path
from typing import Any

from omnia_dev_engine.cognitive.capability_discovery_v1 import (
    CapabilityDiscoveryV1,
)
from omnia_dev_engine.cognitive.cognitive_genesis_v1 import (
    OUTCOME_VERIFIED_EXECUTED_OK,
    PersistentGenesisLedger,
)
from omnia_dev_engine.cognitive.cognitive_loop_designer_v1 import (
    DESIGN_OUTCOME_APPLIED_FAILED,
    DESIGN_OUTCOME_APPLIED_OK,
    CognitiveLoopDesignerV1,
    DesignerError,
    PersistentDesignLedger,
)
from omnia_dev_engine.cognitive.cognitive_selfloop_v1 import (
    CognitiveSelfLoopV1,
)

AUTOLOOP_VERSION = "cognitive_autoloop_v1"


class AutoLoopError(Exception):
    pass


class CognitiveAutoLoopV1:
    """N fully self-designed cycles: design -> run -> audit -> repeat."""

    def __init__(self, repo_root: str | Path) -> None:
        root = Path(repo_root)
        if not root.is_dir():
            raise AutoLoopError("REPO_ROOT_MISSING")
        self._repo_root = root
        self._loop = CognitiveSelfLoopV1(repo_root)
        self._designer = CognitiveLoopDesignerV1(repo_root)

    # -- helpers ------------------------------------------------------

    @staticmethod
    def _workspace(
        workspace_root: str | Path, allowed_root: str | Path
    ) -> None:
        ws = Path(workspace_root)
        root = Path(allowed_root)
        if not root.is_dir():
            raise AutoLoopError("ALLOWED_ROOT_MISSING")
        resolved_root = root.resolve()
        try:
            resolved_ws = ws.resolve()
            resolved_ws.relative_to(resolved_root)
        except ValueError as exc:
            raise AutoLoopError(
                "WORKSPACE_OUTSIDE_ALLOWED_ROOT:" + str(ws)
            ) from exc

    def _registry(
        self, registry: dict[str, Any] | None,
        packages: tuple[str, ...] | None,
    ) -> dict[str, Any]:
        if registry is not None:
            return registry
        if packages is None:
            return CapabilityDiscoveryV1(self._repo_root).discover()
        return CapabilityDiscoveryV1(
            self._repo_root, packages=packages
        ).discover()

    # -- the autonomous loop -------------------------------------------

    def run(
        self,
        *,
        genesis_id: str,
        genesis_ledger: PersistentGenesisLedger,
        design_ledger: PersistentDesignLedger,
        workspace_root: str | Path,
        allowed_root: str | Path,
        cycles: int = 1,
        registry: dict[str, Any] | None = None,
        packages: tuple[str, ...] | None = None,
        candidate_pool: list[str] | tuple[str, ...] | None = None,
        max_stages: int = 2,
        objective_prefix: str = "autonomous",
    ) -> dict[str, Any]:
        if not isinstance(cycles, int) or isinstance(cycles, bool) or cycles < 1:
            raise AutoLoopError("INVALID_CYCLES")
        if not isinstance(genesis_ledger, PersistentGenesisLedger):
            raise AutoLoopError("INVALID_GENESIS_LEDGER")
        if not isinstance(design_ledger, PersistentDesignLedger):
            raise AutoLoopError("INVALID_DESIGN_LEDGER")
        # Geometry first (hard error), then knowledge.
        self._workspace(workspace_root, allowed_root)
        registry = self._registry(registry, packages)

        cycle_reports: list[dict[str, Any]] = []
        design_shas: list[str] = []
        design_outcomes: list[str] = []
        lessons: list[str] = []

        for cycle in range(1, cycles + 1):
            # 1. The loop designs its own cycle from the real ledger.
            try:
                design = self._designer.design(
                    genesis_id=genesis_id,
                    ledger=genesis_ledger,
                    registry=registry,
                    candidate_pool=candidate_pool,
                    max_stages=max_stages,
                    objective_prefix=objective_prefix,
                )
            except DesignerError as exc:
                raise AutoLoopError(
                    "DESIGN_FAILED:" + str(exc)
                ) from exc

            # 2. Run ONE real selfloop cycle with the designed bindings.
            report = self._loop.run(
                genesis_id=genesis_id,
                objective=design.objective,
                bindings=design.to_bindings(),
                ledger=genesis_ledger,
                workspace_root=workspace_root,
                allowed_root=allowed_root,
                cycles=1,
                registry=registry,
            )
            for lesson in report["final_lessons"]:
                if lesson not in lessons:
                    lessons.append(lesson)

            # 3. Audit the design decision (outcome of what it produced).
            outcome = report["outcomes"][0]
            design_outcome = (
                DESIGN_OUTCOME_APPLIED_OK
                if outcome == OUTCOME_VERIFIED_EXECUTED_OK
                else DESIGN_OUTCOME_APPLIED_FAILED
            )
            design_ledger.record(design, outcome=design_outcome)

            design_shas.append(design.design_sha256)
            design_outcomes.append(design_outcome)
            syn = report["cycle_reports"][0].get("synthesis")
            cycle_reports.append({
                "autoloop_version": AUTOLOOP_VERSION,
                "cycle": cycle,
                "design_sha256": design.design_sha256,
                "designed_bindings": [
                    b["capability_id"] for b in design.bindings
                ],
                "objective": design.objective,
                "design_outcome": design_outcome,
                "outcome": outcome,
                "error": report["cycle_reports"][0].get("error", ""),
                "self_extension_verified":
                    report["self_extension_verified"],
                "new_capability_id": (
                    syn["new_capability_id"] if syn else None
                ),
                "lessons_for_next": report["final_lessons"],
            })

        ok = OUTCOME_VERIFIED_EXECUTED_OK
        return {
            "autoloop_version": AUTOLOOP_VERSION,
            "genesis_id": genesis_id,
            "cycles_requested": cycles,
            "cycles_run": len(cycle_reports),
            "design_sha256s": design_shas,
            "designs_all_distinct": (
                len(set(design_shas)) == len(design_shas)
            ),
            "design_outcomes": design_outcomes,
            "outcomes": [r["outcome"] for r in cycle_reports],
            "all_executed_ok": all(
                r["outcome"] == ok for r in cycle_reports
            ),
            "self_extension_verified": all(
                r["self_extension_verified"] for r in cycle_reports
            ),
            "self_designing": True,
            "final_lessons": lessons,
            "cycle_reports": cycle_reports,
        }
P69MOD
cat > "$D2.new" <<'P69TST'
"""Tests for cognitive_autoloop_v1 — the fully self-designing loop."""

import hashlib
import json
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

from omnia_dev_engine.cognitive.capability_discovery_v1 import (
    CapabilityDiscoveryV1,
)
from omnia_dev_engine.cognitive.cognitive_genesis_v1 import (
    OUTCOME_VERIFIED_EXEC_FAILED,
    OUTCOME_VERIFIED_EXECUTED_OK,
    GenesisManifest,
    PersistentGenesisLedger,
)
from omnia_dev_engine.cognitive.cognitive_loop_designer_v1 import (
    DESIGN_OUTCOME_APPLIED_FAILED,
    DESIGN_OUTCOME_APPLIED_OK,
    PersistentDesignLedger,
)
from omnia_dev_engine.cognitive.cognitive_autoloop_v1 import (
    AUTOLOOP_VERSION,
    AutoLoopError,
    CognitiveAutoLoopV1,
)


def _canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


_HELPER_ALPHA = textwrap.dedent(
    """
    def zero_one():
        return 1

    def add_one(x):
        return x + 1

    def answer():
        return 42

    def boom():
        raise RuntimeError("boom-capability")
    """
).lstrip()

_HELPER_MODULE = "omnia_autoloop_support_alpha"


def _make_registry(entries):
    caps = []
    for module, qualname, kind in entries:
        caps.append({
            "capability_id": f"{module}:{qualname}",
            "module": module,
            "qualname": qualname,
            "kind": kind,
            "docstring": "",
            "module_sha256": "0" * 64,
        })
    reg = {
        "discovery_version": "capability_discovery_v1",
        "packages_scanned": [],
        "modules_scanned": len(entries),
        "module_records": [],
        "capabilities": caps,
    }
    reg["registry_sha256"] = hashlib.sha256(_canonical(reg)).hexdigest()
    return reg


class AutoLoopSupport(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        helpers_dir = Path(self._tmp.name) / "helpers"
        helpers_dir.mkdir()
        (helpers_dir / f"{_HELPER_MODULE}.py").write_text(
            _HELPER_ALPHA, encoding="utf-8"
        )
        self._helpers_dir = helpers_dir
        self._sys_path_added = str(helpers_dir) not in sys.path
        if self._sys_path_added:
            sys.path.insert(0, str(helpers_dir))

        self.registry = _make_registry([
            (_HELPER_MODULE, "zero_one", "function"),
            (_HELPER_MODULE, "add_one", "function"),
            (_HELPER_MODULE, "answer", "function"),
            (_HELPER_MODULE, "boom", "function"),
        ])
        self.autoloop = CognitiveAutoLoopV1(helpers_dir)
        self.ledger_dir = tempfile.mkdtemp(prefix="autoloop-ledger-")

        root_tmp = tempfile.mkdtemp(prefix="autoloop-root-")
        self.allowed_root = root_tmp
        self.workspace = str(Path(root_tmp) / "ws")
        Path(self.workspace).mkdir()

    def tearDown(self):
        if self._sys_path_added:
            sys.path.remove(str(self._helpers_dir))
        self._tmp.cleanup()

    def _gledger(self, name="genesis.db"):
        return PersistentGenesisLedger(Path(self.ledger_dir) / name)

    def _dledger(self, name="design.db"):
        return PersistentDesignLedger(Path(self.ledger_dir) / name)

    def _seed_failure(self, ledger, genesis_id, revision, caps):
        stages = tuple(
            {
                "stage": i,
                "role": f"stage-{i}",
                "capability_id": cid,
                "module": cid.split(":")[0],
                "qualname": cid.split(":")[1],
                "kind": "function",
                "module_sha256": "0" * 64,
            }
            for i, cid in enumerate(caps, start=1)
        )
        manifest = GenesisManifest(
            genesis_id=genesis_id,
            revision=revision,
            objective="seeded",
            registry_sha256=self.registry["registry_sha256"],
            stages=stages,
        )
        ledger.record(
            manifest=manifest,
            generated_sha256="1" * 64,
            outcome=OUTCOME_VERIFIED_EXEC_FAILED,
            error="seeded failure",
        )


class ConstructionTests(AutoLoopSupport):

    def test_version_tag(self):
        self.assertEqual(AUTOLOOP_VERSION, "cognitive_autoloop_v1")

    def test_rejects_missing_repo_root(self):
        with self.assertRaises(AutoLoopError) as ctx:
            CognitiveAutoLoopV1(self._helpers_dir / "no" / "such")
        self.assertIn("REPO_ROOT_MISSING", str(ctx.exception))


class ValidationTests(AutoLoopSupport):

    def _run(self, **overrides):
        kwargs = dict(
            genesis_id="g",
            genesis_ledger=self._gledger(),
            design_ledger=self._dledger(),
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            cycles=1,
            registry=self.registry,
        )
        kwargs.update(overrides)
        return self.autoloop.run(**kwargs)

    def test_rejects_invalid_cycles(self):
        for bad in (0, -1, "2", 1.5, True):
            with self.assertRaises(AutoLoopError) as ctx:
                self._run(cycles=bad)
            self.assertIn("INVALID_CYCLES", str(ctx.exception))

    def test_rejects_invalid_genesis_ledger(self):
        for bad in (None, "ledger", 5):
            with self.assertRaises(AutoLoopError) as ctx:
                self._run(genesis_ledger=bad)
            self.assertIn("INVALID_GENESIS_LEDGER", str(ctx.exception))

    def test_rejects_invalid_design_ledger(self):
        for bad in (None, "ledger", 5):
            with self.assertRaises(AutoLoopError) as ctx:
                self._run(design_ledger=bad)
            self.assertIn("INVALID_DESIGN_LEDGER", str(ctx.exception))

    def test_geometry_workspace_outside_allowed_root_is_hard_error(self):
        outside = tempfile.mkdtemp(prefix="autoloop-outside-")
        with self.assertRaises(AutoLoopError) as ctx:
            self._run(workspace_root=outside)
        self.assertIn("WORKSPACE_OUTSIDE_ALLOWED_ROOT", str(ctx.exception))

    def test_geometry_allowed_root_missing_is_hard_error(self):
        with self.assertRaises(AutoLoopError) as ctx:
            self._run(
                allowed_root=self.allowed_root + "/no/such/dir")
        self.assertIn("ALLOWED_ROOT_MISSING", str(ctx.exception))


class AutonomousRunTests(AutoLoopSupport):

    def test_three_cycles_no_manual_bindings(self):
        gledger = self._gledger()
        dledger = self._dledger()
        report = self.autoloop.run(
            genesis_id="auto",
            genesis_ledger=gledger,
            design_ledger=dledger,
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            cycles=3,
            registry=self.registry,
        )
        # Cycle 1: exploration picks 'answer' (zero-arg, untried, first
        # by id). Cycle 2: 'boom' (untried zero-arg) -> fails. Cycle 3:
        # boom excluded -> 'zero_one'.
        self.assertEqual(report["cycles_run"], 3)
        self.assertEqual(
            report["outcomes"],
            [OUTCOME_VERIFIED_EXECUTED_OK,
             OUTCOME_VERIFIED_EXEC_FAILED,
             OUTCOME_VERIFIED_EXECUTED_OK],
        )
        self.assertEqual(report["design_outcomes"],
                         ["DESIGN_APPLIED_OK",
                          "DESIGN_APPLIED_FAILED",
                          "DESIGN_APPLIED_OK"])
        self.assertTrue(report["designs_all_distinct"])
        self.assertTrue(report["self_designing"])
        self.assertFalse(report["all_executed_ok"])
        # The failed capability is data: excluded afterwards.
        first = report["cycle_reports"][0]["designed_bindings"]
        second = report["cycle_reports"][1]["designed_bindings"]
        third = report["cycle_reports"][2]["designed_bindings"]
        self.assertNotIn(f"{_HELPER_MODULE}:boom", first)
        self.assertEqual(
            second[0], f"{_HELPER_MODULE}:boom")
        self.assertNotIn(f"{_HELPER_MODULE}:boom", third)
        self.assertIn("boom-capability", " ".join(
            report["final_lessons"]))
        gledger.close(); dledger.close()

    def test_design_ledger_records_every_decision(self):
        gledger = self._gledger()
        dledger = self._dledger()
        report = self.autoloop.run(
            genesis_id="audit",
            genesis_ledger=gledger,
            design_ledger=dledger,
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            cycles=2,
            registry=self.registry,
        )
        rows = dledger.list_designs("audit")
        self.assertEqual(len(rows), 2)
        self.assertEqual(
            [r["design_sha256"] for r in rows],
            report["design_sha256s"],
        )
        self.assertEqual(
            [r["outcome"] for r in rows],
            report["design_outcomes"],
        )
        self.assertEqual(rows[0]["objective"],
                         report["cycle_reports"][0]["objective"])
        gledger.close(); dledger.close()

    def test_successful_run_self_extension_verified(self):
        report = self.autoloop.run(
            genesis_id="ext",
            genesis_ledger=self._gledger(),
            design_ledger=self._dledger(),
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            cycles=1,
            registry=self.registry,
            candidate_pool=[
                f"{_HELPER_MODULE}:answer",
                f"{_HELPER_MODULE}:add_one",
            ],
        )
        self.assertEqual(report["outcomes"],
                         [OUTCOME_VERIFIED_EXECUTED_OK])
        self.assertTrue(report["all_executed_ok"])
        self.assertTrue(report["self_extension_verified"])
        new_cap = report["cycle_reports"][0]["new_capability_id"]
        self.assertTrue(
            new_cap.startswith("generated.genesis_ext_r0:"))
        self.assertEqual(
            report["cycle_reports"][0]["designed_bindings"],
            [f"{_HELPER_MODULE}:answer",
             f"{_HELPER_MODULE}:add_one"],
        )

    def test_deterministic_design_chain(self):
        digests = []
        for name in ("a", "b"):
            gledger = self._gledger(name + ".db")
            dledger = self._dledger(name + ".db")
            report = self.autoloop.run(
                genesis_id="det",
                genesis_ledger=gledger,
                design_ledger=dledger,
                workspace_root=self.workspace,
                allowed_root=self.allowed_root,
                cycles=2,
                registry=self.registry,
                candidate_pool=[
                    f"{_HELPER_MODULE}:answer",
                    f"{_HELPER_MODULE}:add_one",
                ],
            )
            digests.append(report["design_sha256s"])
            gledger.close(); dledger.close()
        self.assertEqual(digests[0], digests[1])

    def test_no_viable_candidates_surfaces_as_design_failed(self):
        gledger = self._gledger()
        # Every zero-arg candidate failed before the loop even started.
        self._seed_failure(gledger, "hist", 0,
                           [f"{_HELPER_MODULE}:answer"])
        self._seed_failure(gledger, "hist", 1,
                           [f"{_HELPER_MODULE}:zero_one"])
        self._seed_failure(gledger, "hist", 2,
                           [f"{_HELPER_MODULE}:boom"])
        with self.assertRaises(AutoLoopError) as ctx:
            self.autoloop.run(
                genesis_id="dead",
                genesis_ledger=gledger,
                design_ledger=self._dledger(),
                workspace_root=self.workspace,
                allowed_root=self.allowed_root,
                cycles=1,
                registry=self.registry,
            )
        self.assertIn("DESIGN_FAILED:NO_VIABLE_CANDIDATES",
                      str(ctx.exception))
        gledger.close()

    def test_explicit_candidate_pool_restricts_the_world(self):
        report = self.autoloop.run(
            genesis_id="pool",
            genesis_ledger=self._gledger(),
            design_ledger=self._dledger(),
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            cycles=2,
            registry=self.registry,
            candidate_pool=[
                f"{_HELPER_MODULE}:zero_one",
                f"{_HELPER_MODULE}:add_one",
            ],
        )
        for cr in report["cycle_reports"]:
            for cid in cr["designed_bindings"]:
                self.assertIn(cid, (
                    f"{_HELPER_MODULE}:zero_one",
                    f"{_HELPER_MODULE}:add_one",
                ))
        self.assertEqual(report["outcomes"],
                         [OUTCOME_VERIFIED_EXECUTED_OK] * 2)

    def test_real_discovery_packages_mode(self):
        # No injected registry: the REAL AST scanner over a real tree.
        repo = Path(tempfile.mkdtemp(prefix="autoloop-repo-"))
        pkg = repo / "helpers"
        pkg.mkdir()
        (pkg / f"{_HELPER_MODULE}.py").write_text(
            _HELPER_ALPHA, encoding="utf-8")
        sys.path.insert(0, str(repo))
        self.addCleanup(sys.path.remove, str(repo))
        autoloop = CognitiveAutoLoopV1(repo)
        report = autoloop.run(
            genesis_id="real",
            genesis_ledger=self._gledger("real.db"),
            design_ledger=self._dledger("real.db"),
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            cycles=1,
            packages=("helpers",),
        )
        # 'answer' is the first untried zero-arg candidate
        # alphabetically ('add_one' is positional; 'answer' < 'boom'):
        # a full successful self-extending cycle over a REAL discovery
        # registry, with zero manual bindings.
        self.assertEqual(report["outcomes"],
                         [OUTCOME_VERIFIED_EXECUTED_OK])
        self.assertTrue(report["self_extension_verified"])
        self.assertEqual(
            report["cycle_reports"][0]["designed_bindings"],
            [f"helpers.{_HELPER_MODULE}:answer",
             f"helpers.{_HELPER_MODULE}:add_one"],
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
P69TST
echo "$D1_SHA  $D1.new" | sha256sum -c - >/dev/null 2>&1 || { echo "069_MODULE_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new"; exit 1; }
echo "$D2_SHA  $D2.new" | sha256sum -c - >/dev/null 2>&1 || { echo "069_TESTS_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new"; exit 1; }
mv "$D1.new" "$D1"
mv "$D2.new" "$D2"
python tools/test_inventory.py | python3 -c "
import json, sys
d = json.load(sys.stdin)
t = d['totals']
ok = (t['files'] == 159 and t['tests'] == 1153 and t['mock_call_sites'] == 11)
if not ok:
    print('069_INVARIANT_FAIL: total=%d/%d/%d' % (t['files'], t['tests'], t['mock_call_sites']))
    sys.exit(1)
print('069_INVARIANT_OK: 159/1153/11 (cognitive step: +1 test file, +14 tests, the fully self-designing loop)')
" || { echo "069_INVARIANT_GATE_FAIL"; exit 1; }
echo "069_AUTOLOOP_OK"
echo "069_APPLIED"
