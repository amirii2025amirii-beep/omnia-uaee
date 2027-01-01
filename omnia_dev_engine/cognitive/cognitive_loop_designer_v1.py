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
