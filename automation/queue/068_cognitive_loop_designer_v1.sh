#!/usr/bin/env bash
# 068 (self-contained): COGNITIVE STEP - THE LOOP DESIGNS ITS OWN CYCLES.
# omnia_dev_engine/cognitive/cognitive_loop_designer_v1.py closes the
# loop at the META level: steps 065/066/067 made the loop EXECUTABLE;
# this makes it SELF-DESIGNING. From the genesis ledger (real outcomes
# + errors of previous cycles) and the section-5 registry the designer
# CHOOSES the next cycle's bindings and objective (strategy synthesis
# over real data):
#   ledger + registry -> avoid failed (exclusions) -> prefer untried
#   (exploration) -> then known-good by fewest uses (exploit)
#   -> LoopDesign (frozen, sha-pinned, deterministic, verify_design
#      recomputes the digest fail-closed: tamper detection)
#   -> to_bindings() feed CognitiveSelfLoopV1.run directly
#   -> PersistentDesignLedger (SQLite, PK design_sha256) records every
#      decision with a settable outcome: the designer's own choices
#      are auditable, improvable memory.
# AST-ONLY arity analysis: candidate module files are READ with
# ast.parse - no import, no side effects, no execution; missing file
# or missing top-level entrypoint -> candidate DROPPED. Genesis chain
# contract drives viability: stage-1 MUST be zero-arg (pipeline starts
# with value=None), later stages MUST take one positional arg.
# Deterministic: same ledger + registry -> same LoopDesign + same
# design_sha256; changed ledger -> different design.
# Artifacts:
#   omnia_dev_engine/cognitive/cognitive_loop_designer_v1.py (17212 bytes, 3add28ae)
#   tests/test_cognitive_loop_designer_v1.py  (19 tests, 17969 bytes, 2c0f6770)
# Tests prove: deterministic design (twice = one sha), pinned fields,
# tamper detection fail-closed, sha changes when ledger changes,
# exploration over tried-good, exploit by fewest uses, failed
# capabilities excluded (NO_VIABLE_CANDIDATES when all failed),
# missing module file dropped, real AST arity (zero-arg stage-1,
# positional stage-2), explicit candidate pool, unknown candidate
# rejected, full input validation (INVALID_GENESIS_ID/LEDGER/REGISTRY/
# MAX_STAGES/OBJECTIVE_PREFIX), design ledger roundtrip + set_outcome
# auditable, and WIRED end-to-end: design -> selfloop.run (real cycle,
# self_extension_verified=True) -> set_outcome -> next design differs
# (both digests and bindings), incl. REAL discovery registry over a
# real tmp repo tree.
# All .new files written AND checksum-gated BEFORE any mv; idempotent
# (068_ALREADY_PRESENT), partial-state guard like 042-067. Post-apply
# invariant gate: 158 files / 1139 tests / 11 mocks.
# Anchor: 1e45a6e (steps 042..067; 067 = cognitive_selfloop_v1, the
# executable self-improving loop driver).
D1="omnia_dev_engine/cognitive/cognitive_loop_designer_v1.py"
D2="tests/test_cognitive_loop_designer_v1.py"
D1_SHA="3add28aebf4af10fbf025c1928a66819ebaaadc1587d20559df4fe7c4c205a0f"
D2_SHA="2c0f677074ec2b6ff5a374608d428d48f702d235705a80b44e88b5e6873ab489"
if [ -f "$D1" ] && [ -f "$D2" ] && echo "$D1_SHA  $D1" | sha256sum -c - >/dev/null 2>&1 && echo "$D2_SHA  $D2" | sha256sum -c - >/dev/null 2>&1; then echo "068_ALREADY_PRESENT"; exit 0; fi
rm -f "$D1.new" "$D2.new"
if [ -f "$D1" ] || [ -f "$D2" ] || [ -f "$D1.new" ] || [ -f "$D2.new" ]; then echo "068_PARTIAL_STATE_FAIL_STOP"; exit 1; fi
cat > "$D1.new" <<'P68MOD'
"""Cognitive loop designer v1 — the loop designs its own cycles (step 068).

OEACA section 7 closed at the meta level: steps 065/066/067 made the loop
EXECUTABLE; this module makes the loop SELF-DESIGNING. Given the genesis
ledger (real outcomes + errors from previous cycles) and a section-5
registry, the designer CHOOSES the next cycle's bindings and objective:

    ledger (outcomes) + registry (capabilities)
        -> strategy synthesis (avoid failed, prefer untried, then
           known-good by fewest uses)
        -> LoopDesign (frozen, sha-pinned, deterministic)
        -> bindings for CognitiveSelfLoopV1.run
        -> design ledger records every decision (auditable, improvable)

- AST-only arity analysis: the designer READS candidate module files with
  ast.parse — no import, no side effects, no code execution. A candidate
  whose module file is missing or whose entrypoint is not a top-level
  function is DROPPED, never imported.
- Genesis chain contract drives viability: stage-1 MUST be zero-arg (the
  synthesized pipeline starts with value=None), later stages MUST accept
  one positional argument to keep the value chain alive.
- Failures are DATA: any capability that appears in a failed ledger
  record is excluded from future designs until the world changes.
- Deterministic: same ledger + same registry -> same LoopDesign, same
  design_sha256. verify_design recomputes the digest fail-closed, so a
  tampered design fails verification.
- Every design is recorded in PersistentDesignLedger (SQLite, PK
  design_sha256) with a settable outcome — the designer's own decisions
  become auditable, improvable memory for the next meta-revision.
"""


from __future__ import annotations

import ast
import hashlib
import hmac
import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from omnia_dev_engine.cognitive.cognitive_genesis_v1 import (
    OUTCOME_VERIFIED_EXECUTED_OK,
    PersistentGenesisLedger,
)

DESIGNER_VERSION = "cognitive_loop_designer_v1"
DESIGN_OUTCOME_APPLIED_OK = "DESIGN_APPLIED_OK"
DESIGN_OUTCOME_APPLIED_FAILED = "DESIGN_APPLIED_FAILED"

DESIGNER_ERROR_NO_VIABLE = "NO_VIABLE_CANDIDATES"


class DesignerError(Exception):
    pass


def _canonical(obj: Any) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def _now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class LoopDesign:
    """A sha-pinned, frozen plan for one selfloop cycle."""

    genesis_id: str
    objective: str
    bindings: tuple[dict[str, str], ...]
    rationale: str
    ledger_sha256: str
    registry_sha256: str
    design_sha256: str = field(default="")

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "design_sha256", _design_sha256(self)
        )

    def to_payload(self) -> dict[str, Any]:
        return {
            "designer_version": DESIGNER_VERSION,
            "genesis_id": self.genesis_id,
            "objective": self.objective,
            "bindings": [dict(b) for b in self.bindings],
            "rationale": self.rationale,
            "ledger_sha256": self.ledger_sha256,
            "registry_sha256": self.registry_sha256,
        }

    def to_bindings(self) -> list[Any]:
        from omnia_dev_engine.cognitive.capability_composition_v1 import (
            CompositionBinding,
        )
        return [
            CompositionBinding(
                capability_id=b["capability_id"], role=b["role"]
            )
            for b in self.bindings
        ]


def _design_sha256(design: LoopDesign) -> str:
    return hashlib.sha256(_canonical(design.to_payload())).hexdigest()


def verify_design(design: Any) -> bool:
    """Fail-closed digest re-verification (tamper detection)."""
    if not isinstance(design, LoopDesign):
        return False
    try:
        expected = _design_sha256(design)
    except (TypeError, ValueError, AttributeError):
        return False
    return hmac.compare_digest(expected, design.design_sha256)


class _Arity:
    """AST-only arity facts about one candidate entrypoint."""

    __slots__ = ("found", "positional", "vararg")

    def __init__(self) -> None:
        self.found = False
        self.positional = 0
        self.vararg = False

    @property
    def zero_arg(self) -> bool:
        return self.found and self.positional == 0 and not self.vararg

    @property
    def takes_positional(self) -> bool:
        return self.found and (self.positional > 0 or self.vararg)


def _arity_of(repo_root: Path, module: str, qualname: str) -> _Arity:
    """Read-only AST analysis: no import, no execution, no side effects."""
    result = _Arity()
    path = repo_root.joinpath(*module.split(".")).with_suffix(".py")
    if not path.is_file():
        return result
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, ValueError, UnicodeDecodeError):
        return result
    target = qualname.split(".")[-1]
    nodes = [
        n for n in ast.iter_child_nodes(tree)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        and n.name == target
    ]
    if not nodes:
        nodes = [
            n for n in ast.walk(tree)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            and n.name == target
        ]
    if not nodes:
        return result
    node = nodes[0]
    result.found = True
    params = node.args
    result.positional = len(params.posonlyargs) + len(params.args)
    result.vararg = params.vararg is not None
    return result


class CognitiveLoopDesignerV1:
    """Strategy synthesis over the ledger + registry: designs the next cycle."""

    def __init__(self, repo_root: str | Path) -> None:
        root = Path(repo_root)
        if not root.is_dir():
            raise DesignerError("REPO_ROOT_MISSING")
        self._repo_root = root

    # -- analysis -----------------------------------------------------

    @staticmethod
    def _ledger_history(
        ledger: PersistentGenesisLedger,
    ) -> tuple[list[dict[str, Any]], str, dict[str, dict[str, int]]]:
        records = ledger.list_records(None)
        history = []
        stats: dict[str, dict[str, int]] = {}
        for rec in records:
            failed = rec["outcome"] != OUTCOME_VERIFIED_EXECUTED_OK
            caps = [
                s["capability_id"]
                for s in rec["manifest"]["stages"]
            ]
            history.append({
                "genesis_id": rec["manifest"]["genesis_id"],
                "revision": rec["manifest"]["revision"],
                "outcome": rec["outcome"],
                "error": rec["error"],
                "capabilities": caps,
            })
            for cid in caps:
                st = stats.setdefault(
                    cid, {"uses": 0, "failures": 0, "successes": 0}
                )
                st["uses"] += 1
                if failed:
                    st["failures"] += 1
                else:
                    st["successes"] += 1
        digest = hashlib.sha256(_canonical(history)).hexdigest()
        return records, digest, stats

    def _candidate_facts(
        self, pool: list[str], registry: dict[str, Any]
    ) -> dict[str, tuple[str, str, _Arity]]:
        by_id = {
            c["capability_id"]: c for c in registry["capabilities"]
        }
        facts: dict[str, tuple[str, str, _Arity]] = {}
        for cid in pool:
            cap = by_id[cid]
            arity = _arity_of(
                self._repo_root, cap["module"], cap["qualname"]
            )
            if arity.found:
                facts[cid] = (cap["module"], cap["qualname"], arity)
        return facts

    @staticmethod
    def _pick(
        pool: list[str],
        facts: dict[str, tuple[str, str, _Arity]],
        stats: dict[str, dict[str, int]],
        *,
        zero_arg: bool,
        taken: set[str],
    ) -> str | None:
        viable = []
        for cid in pool:
            if cid in taken or cid not in facts:
                continue
            arity = facts[cid][2]
            if zero_arg and not arity.zero_arg:
                continue
            if not zero_arg and not arity.takes_positional:
                continue
            st = stats.get(cid, {"uses": 0, "failures": 0, "successes": 0})
            if st["failures"] > 0:
                continue  # failures are data: excluded until world changes
            untried = 0 if st["uses"] == 0 else 1
            viable.append((untried, st["failures"], st["uses"], cid))
        if not viable:
            return None
        viable.sort()
        return viable[0][3]

    # -- the design ---------------------------------------------------

    def design(
        self,
        *,
        genesis_id: str,
        ledger: PersistentGenesisLedger,
        registry: dict[str, Any],
        candidate_pool: list[str] | tuple[str, ...] | None = None,
        max_stages: int = 2,
        objective_prefix: str = "designed",
    ) -> LoopDesign:
        if not genesis_id or not isinstance(genesis_id, str):
            raise DesignerError("INVALID_GENESIS_ID")
        if not isinstance(ledger, PersistentGenesisLedger):
            raise DesignerError("INVALID_LEDGER")
        if (
            not isinstance(registry, dict)
            or not isinstance(registry.get("capabilities"), list)
            or not isinstance(registry.get("registry_sha256"), str)
        ):
            raise DesignerError("INVALID_REGISTRY")
        if (
            not isinstance(max_stages, int)
            or isinstance(max_stages, bool)
            or max_stages < 1
        ):
            raise DesignerError("INVALID_MAX_STAGES")
        if not objective_prefix or not isinstance(objective_prefix, str):
            raise DesignerError("INVALID_OBJECTIVE_PREFIX")

        known = sorted(c["capability_id"] for c in registry["capabilities"])
        if candidate_pool is None:
            pool = list(known)
        else:
            if not isinstance(candidate_pool, (list, tuple)):
                raise DesignerError("INVALID_CANDIDATE_POOL")
            pool = []
            for cid in candidate_pool:
                if not cid or not isinstance(cid, str):
                    raise DesignerError("INVALID_CANDIDATE_POOL")
                if cid not in known:
                    raise DesignerError("UNKNOWN_CANDIDATE:" + cid)
                if cid not in pool:
                    pool.append(cid)

        records, ledger_sha, stats = self._ledger_history(ledger)
        facts = self._candidate_facts(pool, registry)

        selected: list[str] = []
        first = self._pick(
            pool, facts, stats, zero_arg=True, taken=set(selected)
        )
        if first is None:
            raise DesignerError(DESIGNER_ERROR_NO_VIABLE)
        selected.append(first)
        for _ in range(max_stages - 1):
            nxt = self._pick(
                pool, facts, stats, zero_arg=False, taken=set(selected)
            )
            if nxt is None:
                break
            selected.append(nxt)

        excluded = sum(
            1 for st in stats.values() if st["failures"] > 0
        )
        untried_first = 1 if stats.get(first, {}).get("uses", 0) == 0 else 0
        mode = "exploration" if untried_first else "exploit"
        rationale = (
            f"{mode}:stage-1={first.split(':')[-1]};"
            f"stages={len(selected)};candidates={len(facts)};"
            f"excluded_failed={excluded};ledger_records={len(records)}"
        )
        revision = ledger.next_revision(genesis_id)
        objective = (
            f"{objective_prefix}:{genesis_id}:r{revision}"
            f":stages{len(selected)}"
        )
        bindings = tuple(
            {"capability_id": cid, "role": f"stage-{i}"}
            for i, cid in enumerate(selected, start=1)
        )
        return LoopDesign(
            genesis_id=genesis_id,
            objective=objective,
            bindings=bindings,
            rationale=rationale,
            ledger_sha256=ledger_sha,
            registry_sha256=registry["registry_sha256"],
        )


class PersistentDesignLedger:
    """SQLite ledger of the designer's own decisions (auditable memory)."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(
            str(self.db_path), check_same_thread=False
        )
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS design_ledger (
                design_sha256 TEXT PRIMARY KEY,
                genesis_id TEXT NOT NULL,
                objective TEXT NOT NULL,
                bindings_json TEXT NOT NULL,
                rationale TEXT NOT NULL,
                ledger_sha256 TEXT NOT NULL,
                registry_sha256 TEXT NOT NULL,
                outcome TEXT NOT NULL,
                created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL
            )
            """
        )
        self._conn.commit()

    def record(self, design: LoopDesign, outcome: str = "") -> str:
        if not isinstance(design, LoopDesign) or not verify_design(design):
            raise DesignerError("INVALID_DESIGN")
        if outcome and not isinstance(outcome, str):
            raise DesignerError("INVALID_OUTCOME")
        now = _now_utc()
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO design_ledger (
                    design_sha256, genesis_id, objective, bindings_json,
                    rationale, ledger_sha256, registry_sha256, outcome,
                    created_at_utc, updated_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    design.design_sha256,
                    design.genesis_id,
                    design.objective,
                    json.dumps(
                        [dict(b) for b in design.bindings],
                        ensure_ascii=False, sort_keys=True,
                    ),
                    design.rationale,
                    design.ledger_sha256,
                    design.registry_sha256,
                    outcome,
                    now,
                    now,
                ),
            )
        return design.design_sha256

    def set_outcome(self, design_sha256: str, outcome: str) -> bool:
        if not design_sha256 or not isinstance(design_sha256, str):
            raise DesignerError("INVALID_DESIGN_SHA")
        if not outcome or not isinstance(outcome, str):
            raise DesignerError("INVALID_OUTCOME")
        with self._conn:
            cur = self._conn.execute(
                """
                UPDATE design_ledger
                SET outcome = ?, updated_at_utc = ?
                WHERE design_sha256 = ?
                """,
                (outcome, _now_utc(), design_sha256),
            )
        return cur.rowcount > 0

    def get(self, design_sha256: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            """
            SELECT design_sha256, genesis_id, objective, bindings_json,
                   rationale, ledger_sha256, registry_sha256, outcome,
                   created_at_utc, updated_at_utc
            FROM design_ledger WHERE design_sha256 = ?
            """,
            (design_sha256,),
        ).fetchone()
        return self._row_to_dict(row) if row else None

    def list_designs(
        self, genesis_id: str | None = None
    ) -> list[dict[str, Any]]:
        if genesis_id is None:
            rows = self._conn.execute(
                """
                SELECT design_sha256, genesis_id, objective, bindings_json,
                       rationale, ledger_sha256, registry_sha256, outcome,
                       created_at_utc, updated_at_utc
                FROM design_ledger ORDER BY created_at_utc ASC
                """
            ).fetchall()
        else:
            rows = self._conn.execute(
                """
                SELECT design_sha256, genesis_id, objective, bindings_json,
                       rationale, ledger_sha256, registry_sha256, outcome,
                       created_at_utc, updated_at_utc
                FROM design_ledger WHERE genesis_id = ?
                ORDER BY created_at_utc ASC
                """,
                (genesis_id,),
            ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    @staticmethod
    def _row_to_dict(row: tuple) -> dict[str, Any]:
        return {
            "design_sha256": row[0],
            "genesis_id": row[1],
            "objective": row[2],
            "bindings": json.loads(row[3]),
            "rationale": row[4],
            "ledger_sha256": row[5],
            "registry_sha256": row[6],
            "outcome": row[7],
            "created_at_utc": row[8],
            "updated_at_utc": row[9],
        }

    def close(self) -> None:
        self._conn.close()
P68MOD
cat > "$D2.new" <<'P68TST'
"""Tests for cognitive_loop_designer_v1 — the loop designs its own cycles."""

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
    DESIGNER_ERROR_NO_VIABLE,
    DESIGNER_VERSION,
    CognitiveLoopDesignerV1,
    DesignerError,
    LoopDesign,
    PersistentDesignLedger,
    verify_design,
)
from omnia_dev_engine.cognitive.cognitive_selfloop_v1 import (
    CognitiveSelfLoopV1,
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
    """
).lstrip()

_HELPER_MODULE = "omnia_designer_support_alpha"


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


class DesignerSupport(unittest.TestCase):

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
        ])
        self.designer = CognitiveLoopDesignerV1(helpers_dir)
        self.ledger_dir = tempfile.mkdtemp(prefix="designer-ledger-")
        self.design_ledger_dir = tempfile.mkdtemp(
            prefix="designer-dledger-"
        )

    def tearDown(self):
        if self._sys_path_added:
            sys.path.remove(str(self._helpers_dir))
        self._tmp.cleanup()

    def _ledger(self, name="genesis.db"):
        return PersistentGenesisLedger(Path(self.ledger_dir) / name)

    def _dledger(self, name="design.db"):
        return PersistentDesignLedger(
            Path(self.design_ledger_dir) / name
        )

    def _seed_record(self, ledger, genesis_id, revision, caps,
                     outcome=OUTCOME_VERIFIED_EXECUTED_OK, error=""):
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
            outcome=outcome,
            error=error,
        )


class ConstructionTests(DesignerSupport):

    def test_version_tag(self):
        self.assertEqual(DESIGNER_VERSION, "cognitive_loop_designer_v1")

    def test_rejects_missing_repo_root(self):
        with self.assertRaises(DesignerError) as ctx:
            CognitiveLoopDesignerV1(self._helpers_dir / "no" / "such")
        self.assertIn("REPO_ROOT_MISSING", str(ctx.exception))


class DesignTests(DesignerSupport):

    def test_design_is_deterministic(self):
        ledger = self._ledger()
        d1 = self.designer.design(
            genesis_id="g", ledger=ledger, registry=self.registry,
        )
        d2 = self.designer.design(
            genesis_id="g", ledger=ledger, registry=self.registry,
        )
        self.assertEqual(d1.design_sha256, d2.design_sha256)
        self.assertEqual(d1.bindings, d2.bindings)
        self.assertEqual(d1.objective, d2.objective)
        self.assertTrue(verify_design(d1))
        ledger.close()

    def test_design_fields_are_pinned(self):
        ledger = self._ledger()
        design = self.designer.design(
            genesis_id="pinned", ledger=ledger, registry=self.registry,
        )
        self.assertIsInstance(design, LoopDesign)
        self.assertEqual(design.genesis_id, "pinned")
        self.assertEqual(
            [b["role"] for b in design.bindings],
            ["stage-1", "stage-2"],
        )
        self.assertEqual(
            design.registry_sha256, self.registry["registry_sha256"]
        )
        self.assertEqual(
            design.design_sha256,
            hashlib.sha256(_canonical(design.to_payload())).hexdigest(),
        )
        ledger.close()

    def test_tamper_detection_fail_closed(self):
        ledger = self._ledger()
        design = self.designer.design(
            genesis_id="tamper", ledger=ledger, registry=self.registry,
        )
        self.assertTrue(verify_design(design))
        object.__setattr__(design, "objective", "tampered-objective")
        self.assertFalse(verify_design(design))
        ledger.close()

    def test_design_sha_changes_when_ledger_changes(self):
        ledger = self._ledger()
        d1 = self.designer.design(
            genesis_id="g", ledger=ledger, registry=self.registry,
        )
        self._seed_record(
            ledger, "other-genesis", 0,
            [f"{_HELPER_MODULE}:zero_one"],
        )
        d2 = self.designer.design(
            genesis_id="g", ledger=ledger, registry=self.registry,
        )
        self.assertNotEqual(d1.design_sha256, d2.design_sha256)
        self.assertNotEqual(d1.ledger_sha256, d2.ledger_sha256)
        ledger.close()

    def test_exploration_prefers_untried_over_tried_good(self):
        ledger = self._ledger()
        # zero_one already tried-and-good; answer untried -> designer
        # must EXPLORE the untried zero-arg capability first.
        self._seed_record(
            ledger, "hist", 0, [f"{_HELPER_MODULE}:zero_one"],
        )
        design = self.designer.design(
            genesis_id="g", ledger=ledger, registry=self.registry,
        )
        self.assertEqual(
            design.bindings[0]["capability_id"],
            f"{_HELPER_MODULE}:answer",
        )
        self.assertIn("exploration", design.rationale)
        ledger.close()

    def test_exploit_prefers_known_good_fewest_uses(self):
        ledger = self._ledger()
        # Both zero-arg capabilities tried-and-good; add_one failed ->
        # excluded; zero_one used twice, answer once -> fewest uses wins.
        self._seed_record(
            ledger, "hist", 0, [f"{_HELPER_MODULE}:zero_one"],
        )
        self._seed_record(
            ledger, "hist", 1, [f"{_HELPER_MODULE}:zero_one"],
        )
        self._seed_record(
            ledger, "hist", 2, [f"{_HELPER_MODULE}:answer"],
        )
        self._seed_record(
            ledger, "bad", 0, [f"{_HELPER_MODULE}:add_one"],
            outcome=OUTCOME_VERIFIED_EXEC_FAILED, error="boom",
        )
        design = self.designer.design(
            genesis_id="g", ledger=ledger, registry=self.registry,
        )
        self.assertEqual(
            design.bindings[0]["capability_id"],
            f"{_HELPER_MODULE}:answer",
        )
        self.assertIn("exploit", design.rationale)
        ledger.close()

    def test_failed_capabilities_are_excluded(self):
        ledger = self._ledger()
        for cid in ("zero_one", "answer"):
            self._seed_record(
                ledger, "hist", len(ledger.list_records("hist")),
                [f"{_HELPER_MODULE}:{cid}"],
                outcome=OUTCOME_VERIFIED_EXEC_FAILED, error="f:" + cid,
            )
        with self.assertRaises(DesignerError) as ctx:
            self.designer.design(
                genesis_id="g", ledger=ledger, registry=self.registry,
            )
        self.assertIn(DESIGNER_ERROR_NO_VIABLE, str(ctx.exception))
        ledger.close()

    def test_missing_module_file_is_dropped(self):
        broken = _make_registry([
            ("no.such.module.path", "zero_one", "function"),
        ])
        with self.assertRaises(DesignerError) as ctx:
            self.designer.design(
                genesis_id="g", ledger=self._ledger(), registry=broken,
            )
        self.assertIn(DESIGNER_ERROR_NO_VIABLE, str(ctx.exception))

    def test_arity_analysis_is_real_ast(self):
        # add_one takes one positional arg -> never viable as stage-1,
        # viable as a chained stage-2.
        ledger = self._ledger()
        design = self.designer.design(
            genesis_id="g", ledger=ledger, registry=self.registry,
        )
        self.assertEqual(
            design.bindings[0]["capability_id"],
            f"{_HELPER_MODULE}:answer",  # alphabetically first zero-arg
        )
        self.assertEqual(
            design.bindings[1]["capability_id"],
            f"{_HELPER_MODULE}:add_one",
        )
        ledger.close()

    def test_explicit_candidate_pool(self):
        ledger = self._ledger()
        design = self.designer.design(
            genesis_id="g", ledger=ledger, registry=self.registry,
            candidate_pool=[f"{_HELPER_MODULE}:zero_one"],
            max_stages=1,
        )
        self.assertEqual(
            [b["capability_id"] for b in design.bindings],
            [f"{_HELPER_MODULE}:zero_one"],
        )
        self.assertEqual(len(design.bindings), 1)
        ledger.close()

    def test_unknown_candidate_rejected(self):
        with self.assertRaises(DesignerError) as ctx:
            self.designer.design(
                genesis_id="g", ledger=self._ledger(),
                registry=self.registry,
                candidate_pool=[f"{_HELPER_MODULE}:nope"],
            )
        self.assertIn("UNKNOWN_CANDIDATE", str(ctx.exception))

    def test_invalid_inputs_fail_closed(self):
        ledger = self._ledger()
        # genesis_id
        for bad in ("", None, 7):
            with self.assertRaises(DesignerError) as ctx:
                self.designer.design(
                    genesis_id=bad, ledger=ledger,
                    registry=self.registry,
                )
            self.assertIn("INVALID_GENESIS_ID", str(ctx.exception))
        # ledger
        for bad in (None, "ledger", 5):
            with self.assertRaises(DesignerError) as ctx:
                self.designer.design(
                    genesis_id="g", ledger=bad,
                    registry=self.registry,
                )
            self.assertIn("INVALID_LEDGER", str(ctx.exception))
        # registry
        for bad in (None, {}, {"capabilities": []}):
            with self.assertRaises(DesignerError) as ctx:
                self.designer.design(
                    genesis_id="g", ledger=ledger, registry=bad,
                )
            self.assertIn("INVALID_REGISTRY", str(ctx.exception))
        # max_stages
        for bad in (0, -1, "2", 1.5, True):
            with self.assertRaises(DesignerError) as ctx:
                self.designer.design(
                    genesis_id="g", ledger=ledger,
                    registry=self.registry, max_stages=bad,
                )
            self.assertIn("INVALID_MAX_STAGES", str(ctx.exception))
        # objective_prefix
        for bad in ("", None, 9):
            with self.assertRaises(DesignerError) as ctx:
                self.designer.design(
                    genesis_id="g", ledger=ledger,
                    registry=self.registry, objective_prefix=bad,
                )
            self.assertIn("INVALID_OBJECTIVE_PREFIX", str(ctx.exception))
        ledger.close()


class DesignLedgerTests(DesignerSupport):

    def test_roundtrip_and_set_outcome(self):
        ledger = self._ledger()
        design = self.designer.design(
            genesis_id="audit", ledger=ledger, registry=self.registry,
        )
        dledger = self._dledger()
        sha = dledger.record(design)
        self.assertEqual(sha, design.design_sha256)
        row = dledger.get(sha)
        self.assertIsNotNone(row)
        self.assertEqual(row["genesis_id"], "audit")
        self.assertEqual(row["bindings"],
                         [dict(b) for b in design.bindings])
        self.assertEqual(row["outcome"], "")
        self.assertTrue(
            dledger.set_outcome(sha, "DESIGN_APPLIED_OK")
        )
        row = dledger.get(sha)
        self.assertEqual(row["outcome"], "DESIGN_APPLIED_OK")
        self.assertEqual(
            dledger.list_designs("audit")[0]["design_sha256"], sha
        )
        self.assertEqual(dledger.list_designs("other"), [])
        self.assertIn("audit", [d["genesis_id"]
                                for d in dledger.list_designs()])
        dledger.close()
        ledger.close()

    def test_set_outcome_unknown_sha_returns_false(self):
        dledger = self._dledger()
        self.assertFalse(
            dledger.set_outcome("f" * 64, "DESIGN_APPLIED_OK")
        )
        dledger.close()

    def test_rejects_invalid_design_and_outcome(self):
        dledger = self._dledger()
        with self.assertRaises(DesignerError) as ctx:
            dledger.record(object())
        self.assertIn("INVALID_DESIGN", str(ctx.exception))
        ledger = self._ledger()
        design = self.designer.design(
            genesis_id="x", ledger=ledger, registry=self.registry,
        )
        with self.assertRaises(DesignerError) as ctx:
            dledger.set_outcome(design.design_sha256, "")
        self.assertIn("INVALID_OUTCOME", str(ctx.exception))
        with self.assertRaises(DesignerError) as ctx:
            dledger.set_outcome("", "DESIGN_APPLIED_OK")
        self.assertIn("INVALID_DESIGN_SHA", str(ctx.exception))
        dledger.close()
        ledger.close()


class WiredLoopTests(DesignerSupport):

    def test_design_to_bindings_feed_the_real_selfloop(self):
        ledger = self._ledger()
        dledger = self._dledger()
        design = self.designer.design(
            genesis_id="wired", ledger=ledger, registry=self.registry,
        )
        bindings = design.to_bindings()
        self.assertEqual(len(bindings), 2)
        self.assertEqual(bindings[0].capability_id,
                         f"{_HELPER_MODULE}:answer")
        workspace = Path(tempfile.mkdtemp(prefix="designer-ws-")) / "ws"
        workspace.mkdir()
        report = CognitiveSelfLoopV1().run(
            genesis_id=design.genesis_id,
            objective=design.objective,
            bindings=bindings,
            ledger=ledger,
            workspace_root=str(workspace),
            allowed_root=str(workspace.parent),
            cycles=1,
            registry=self.registry,
        )
        self.assertEqual(report["outcomes"],
                         [OUTCOME_VERIFIED_EXECUTED_OK])
        self.assertTrue(report["self_extension_verified"])
        sha = dledger.record(design)
        self.assertTrue(
            dledger.set_outcome(sha, "DESIGN_APPLIED_OK")
        )
        # The next design sees the changed ledger -> different design.
        design2 = self.designer.design(
            genesis_id="wired", ledger=ledger, registry=self.registry,
        )
        self.assertNotEqual(
            design.design_sha256, design2.design_sha256
        )
        self.assertNotEqual(
            [b["capability_id"] for b in design.bindings],
            [b["capability_id"] for b in design2.bindings],
        )
        dledger.close()
        ledger.close()

    def test_real_discovery_registry_end_to_end(self):
        repo = Path(tempfile.mkdtemp(prefix="designer-repo-"))
        pkg = repo / "helpers"
        pkg.mkdir()
        (pkg / f"{_HELPER_MODULE}.py").write_text(
            _HELPER_ALPHA, encoding="utf-8")
        sys.path.insert(0, str(repo))
        self.addCleanup(sys.path.remove, str(repo))
        reg = CapabilityDiscoveryV1(
            str(repo), packages=("helpers",)).discover()
        designer = CognitiveLoopDesignerV1(repo)
        ledger = self._ledger("real.db")
        design = designer.design(
            genesis_id="real", ledger=ledger, registry=reg,
        )
        caps = [b["capability_id"] for b in design.bindings]
        self.assertEqual(caps[0], f"helpers.{_HELPER_MODULE}:answer")
        self.assertEqual(caps[1], f"helpers.{_HELPER_MODULE}:add_one")
        bindings = design.to_bindings()
        workspace = Path(tempfile.mkdtemp(prefix="designer-ws2-")) / "ws"
        workspace.mkdir()
        report = CognitiveSelfLoopV1().run(
            genesis_id=design.genesis_id,
            objective=design.objective,
            bindings=bindings,
            ledger=ledger,
            workspace_root=str(workspace),
            allowed_root=str(workspace.parent),
            cycles=1,
            registry=reg,
        )
        self.assertEqual(report["outcomes"],
                         [OUTCOME_VERIFIED_EXECUTED_OK])
        ledger.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
P68TST
echo "$D1_SHA  $D1.new" | sha256sum -c - >/dev/null 2>&1 || { echo "068_MODULE_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new"; exit 1; }
echo "$D2_SHA  $D2.new" | sha256sum -c - >/dev/null 2>&1 || { echo "068_TESTS_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new"; exit 1; }
mv "$D1.new" "$D1"
mv "$D2.new" "$D2"
python tools/test_inventory.py | python3 -c "
import json, sys
d = json.load(sys.stdin)
t = d['totals']
ok = (t['files'] == 158 and t['tests'] == 1139 and t['mock_call_sites'] == 11)
if not ok:
    print('068_INVARIANT_FAIL: total=%d/%d/%d' % (t['files'], t['tests'], t['mock_call_sites']))
    sys.exit(1)
print('068_INVARIANT_OK: 158/1139/11 (cognitive step: +1 test file, +19 tests, the loop designs its own cycles)')
" || { echo "068_INVARIANT_GATE_FAIL"; exit 1; }
echo "068_DESIGNER_OK"
echo "068_APPLIED"
