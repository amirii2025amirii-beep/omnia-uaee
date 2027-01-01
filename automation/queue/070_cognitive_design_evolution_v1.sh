#!/usr/bin/env bash
# 070 (self-contained): COGNITIVE STEP - THE DESIGNER LEARNS FROM ITSELF.
# omnia_dev_engine/cognitive/cognitive_design_evolution_v1.py closes the
# META-META level: 068 gave the loop a designer (selection rule), 069
# let the loop call its own designer; now the designer's OWN recorded
# decisions (PersistentDesignLedger rows with real outcomes) become
# TRAINING DATA for the selection rule itself:
#   design ledger (decisions + outcomes)
#     -> evolve() -> DesignPolicy (frozen, sha-pinned, deterministic)
#          banned    = capabilities whose every recorded design FAILED
#                      (penalize: never offered to the designer again)
#          preferred = capabilities with recorded successes, ranked by
#                      successes (boost: offered first)
#          stats     = full (uses, ok, failed) audit per capability
#     -> restrict_pool(pool): deterministic, banned-free,
#        preferred-first candidate pool for the NEXT designer cycle
#     -> new outcomes -> new policy_sha256 (the rule that designs the
#        loop is itself evolved by the loop's own results)
# Deterministic: same ledger state -> same policy sha, same pool.
# Fail-closed: verify_policy recomputes the digest (hmac.compare_digest);
# TAMPERED_POLICY is a hard stop; empty ledger -> neutral identity
# policy. Wired end-to-end with the 069 autoloop: round 1 (boom fails)
# -> policy bans boom -> restricted pool -> round 2 all OK, boom never
# designed again; policy sha changes as outcomes accumulate.
# Artifacts:
#   omnia_dev_engine/cognitive/cognitive_design_evolution_v1.py (7392 bytes, 2bb76e33)
#   tests/test_cognitive_design_evolution_v1.py (18 tests, 16363 bytes, dc826a4f)
# Tests prove: neutral policy on empty ledger, ALL-FAILED ban + success
# boost, mixed record not banned but boosted, preferred ranked by
# successes, genesis_id scoping, deterministic policy + adaptation on
# new outcomes, ledger sha tracks history, frozen sha-pinned policy,
# tamper detection (TAMPERED_POLICY), restrict_pool ban/dedup/order/
# order-independence/validation, META-META wired loop with the 069
# autoloop (round1 failure -> policy -> round2 all OK), REAL discovery
# registry end-to-end.
# All .new files written AND checksum-gated BEFORE any mv; idempotent
# (070_ALREADY_PRESENT), partial-state guard like 042-069. Post-apply
# invariant gate: 160 files / 1171 tests / 11 mocks.
# Anchor: 770b614 (steps 042..069; 069 = cognitive_autoloop_v1, the
# fully self-designing loop with zero manual bindings).
D1="omnia_dev_engine/cognitive/cognitive_design_evolution_v1.py"
D2="tests/test_cognitive_design_evolution_v1.py"
D1_SHA="2bb76e339cfafb6dcef675171b2714bef8b890878bdc02d66127cb436bbbfa8e"
D2_SHA="dc826a4f13b3a39fb54c43e5f1875b36da4a125ab857989e7a24f74374ddc2bf"
if [ -f "$D1" ] && [ -f "$D2" ] && echo "$D1_SHA  $D1" | sha256sum -c - >/dev/null 2>&1 && echo "$D2_SHA  $D2" | sha256sum -c - >/dev/null 2>&1; then echo "070_ALREADY_PRESENT"; exit 0; fi
rm -f "$D1.new" "$D2.new"
if [ -f "$D1" ] || [ -f "$D2" ] || [ -f "$D1.new" ] || [ -f "$D2.new" ]; then echo "070_PARTIAL_STATE_FAIL_STOP"; exit 1; fi
cat > "$D1.new" <<'P70MOD'
"""Cognitive design evolution v1 — the designer learns from itself (step 070).

Step 068 gave the loop a designer (selection rule: avoid failed, prefer
untried, then known-good by fewest uses); step 069 let the loop call its
own designer every cycle. This step closes the META-META level: the
designer's own recorded decisions (PersistentDesignLedger rows with
real outcomes) become TRAINING DATA for the selection rule itself.

    design ledger (decisions + outcomes)
        -> CognitiveDesignEvolutionV1.evolve()
        -> DesignPolicy (frozen, sha-pinned, deterministic)
             banned    = capabilities whose every recorded design FAILED
                         (penalize: never offered to the designer again)
             preferred = capabilities with recorded successes, ranked by
                         successes (boost: offered first)
             stats     = full (uses, ok, failed) audit per capability
        -> restrict_pool(pool)
             deterministic, banned-free, preferred-first candidate pool
        -> the NEXT designer cycle consumes the restricted pool
        -> new outcomes -> new policy_sha256
             (the rule that designs the loop is itself evolved by the
              loop's own results — meta-meta learning over real data)

- Deterministic: same design-ledger state -> same DesignPolicy, same
  policy_sha256, same restricted pool, regardless of input order.
- Fail-closed: verify_policy recomputes the digest with
  hmac.compare_digest; a tampered policy is refused by restrict_pool
  with a hard TAMPERED_POLICY stop; an empty ledger yields the neutral
  identity policy (no bans, no boosts) instead of guessing.
- Zero runtime coupling (jarvis untouched); own modules only.
"""


from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from omnia_dev_engine.cognitive.cognitive_loop_designer_v1 import (
    DESIGN_OUTCOME_APPLIED_FAILED,
    DESIGN_OUTCOME_APPLIED_OK,
    PersistentDesignLedger,
)

DESIGN_EVOLUTION_VERSION = "cognitive_design_evolution_v1"


class EvolutionError(Exception):
    pass


def _canonical(obj: Any) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


@dataclass(frozen=True)
class DesignPolicy:
    """A sha-pinned, frozen adaptation of the designer's selection rule."""

    policy_version: str
    genesis_id: str
    banned: tuple[str, ...]
    preferred: tuple[str, ...]
    stats: tuple[tuple[str, int, int, int], ...]
    ledger_sha256: str
    policy_sha256: str = field(default="")

    def __post_init__(self) -> None:
        object.__setattr__(self, "policy_sha256", _policy_sha256(self))

    def to_payload(self) -> dict[str, Any]:
        return {
            "policy_version": self.policy_version,
            "genesis_id": self.genesis_id,
            "banned": list(self.banned),
            "preferred": list(self.preferred),
            "stats": [list(s) for s in self.stats],
            "ledger_sha256": self.ledger_sha256,
        }


def _policy_sha256(policy: DesignPolicy) -> str:
    return hashlib.sha256(_canonical(policy.to_payload())).hexdigest()


def verify_policy(policy: Any) -> bool:
    """Fail-closed digest re-verification (tamper detection)."""
    if not isinstance(policy, DesignPolicy):
        return False
    try:
        expected = _policy_sha256(policy)
    except (TypeError, ValueError, AttributeError):
        return False
    return hmac.compare_digest(expected, policy.policy_sha256)


class CognitiveDesignEvolutionV1:
    """Evolves the designer's selection rule from its own recorded outcomes."""

    def __init__(self, repo_root: str | Path) -> None:
        root = Path(repo_root)
        if not root.is_dir():
            raise EvolutionError("REPO_ROOT_MISSING")
        self._repo_root = root

    # -- analysis ------------------------------------------------------

    @staticmethod
    def _history(
        rows: list[dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], str, dict[str, dict[str, int]]]:
        history: list[dict[str, Any]] = []
        stats: dict[str, dict[str, int]] = {}
        for row in rows:
            outcome = row["outcome"]
            ok = outcome == DESIGN_OUTCOME_APPLIED_OK
            failed = outcome == DESIGN_OUTCOME_APPLIED_FAILED
            caps = [b["capability_id"] for b in row["bindings"]]
            history.append({
                "design_sha256": row["design_sha256"],
                "genesis_id": row["genesis_id"],
                "outcome": outcome,
                "capabilities": caps,
            })
            for cid in caps:
                st = stats.setdefault(
                    cid, {"uses": 0, "ok": 0, "failed": 0}
                )
                st["uses"] += 1
                if ok:
                    st["ok"] += 1
                elif failed:
                    st["failed"] += 1
        digest = hashlib.sha256(_canonical(history)).hexdigest()
        return history, digest, stats

    # -- the policy ----------------------------------------------------

    def evolve(
        self,
        *,
        design_ledger: PersistentDesignLedger,
        genesis_id: str | None = None,
    ) -> DesignPolicy:
        if not isinstance(design_ledger, PersistentDesignLedger):
            raise EvolutionError("INVALID_LEDGER")
        if genesis_id is not None and (
            not isinstance(genesis_id, str) or not genesis_id
        ):
            raise EvolutionError("INVALID_GENESIS_ID")

        rows = design_ledger.list_designs(genesis_id)
        _history_rows, digest, stats = self._history(rows)

        banned = tuple(sorted(
            cid for cid, st in stats.items()
            if st["failed"] > 0 and st["ok"] == 0
        ))
        preferred = tuple(sorted(
            (cid for cid, st in stats.items() if st["ok"] > 0),
            key=lambda cid: (-stats[cid]["ok"], cid),
        ))
        stat_rows = tuple(
            (cid, st["uses"], st["ok"], st["failed"])
            for cid, st in sorted(stats.items())
        )
        return DesignPolicy(
            policy_version=DESIGN_EVOLUTION_VERSION,
            genesis_id=genesis_id or "",
            banned=banned,
            preferred=preferred,
            stats=stat_rows,
            ledger_sha256=digest,
        )

    # -- the application -------------------------------------------------

    def restrict_pool(
        self, policy: DesignPolicy, pool: list[str] | tuple[str, ...]
    ) -> list[str]:
        if not isinstance(policy, DesignPolicy):
            raise EvolutionError("INVALID_POLICY")
        if not verify_policy(policy):
            raise EvolutionError("TAMPERED_POLICY")
        if not isinstance(pool, (list, tuple)) or any(
            not isinstance(cid, str) or not cid for cid in pool
        ):
            raise EvolutionError("INVALID_POOL")

        banned = set(policy.banned)
        unique: list[str] = []
        for cid in pool:
            if cid in banned or cid in unique:
                continue
            unique.append(cid)
        rank = {cid: i for i, cid in enumerate(policy.preferred)}
        unique.sort(key=lambda cid: (
            (0, rank[cid], cid) if cid in rank else (1, 0, cid)
        ))
        return unique
P70MOD
cat > "$D2.new" <<'P70TST'
"""Tests for cognitive_design_evolution_v1 — the designer learns from itself."""

import dataclasses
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
from omnia_dev_engine.cognitive.cognitive_loop_designer_v1 import (
    DESIGN_OUTCOME_APPLIED_FAILED,
    DESIGN_OUTCOME_APPLIED_OK,
    LoopDesign,
    PersistentDesignLedger,
)
from omnia_dev_engine.cognitive.cognitive_autoloop_v1 import (
    CognitiveAutoLoopV1,
)
from omnia_dev_engine.cognitive.cognitive_design_evolution_v1 import (
    DESIGN_EVOLUTION_VERSION,
    CognitiveDesignEvolutionV1,
    DesignPolicy,
    EvolutionError,
    verify_policy,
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

_HELPER_MODULE = "omnia_evolution_support_alpha"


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


class EvolutionSupport(unittest.TestCase):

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
        self.evolver = CognitiveDesignEvolutionV1(helpers_dir)
        self.autoloop = CognitiveAutoLoopV1(helpers_dir)
        self.ledger_dir = tempfile.mkdtemp(prefix="evolution-ledger-")

        root_tmp = tempfile.mkdtemp(prefix="evolution-root-")
        self.allowed_root = root_tmp
        self.workspace = str(Path(root_tmp) / "ws")
        Path(self.workspace).mkdir()

    def tearDown(self):
        if self._sys_path_added:
            sys.path.remove(str(self._helpers_dir))
        self._tmp.cleanup()

    def _dledger(self, name="design.db"):
        return PersistentDesignLedger(Path(self.ledger_dir) / name)

    def _gledger(self, name="genesis.db"):
        from omnia_dev_engine.cognitive.cognitive_genesis_v1 import (
            PersistentGenesisLedger,
        )
        return PersistentGenesisLedger(Path(self.ledger_dir) / name)

    def _design(self, dledger, genesis_id, caps, outcome, nonce="0"):
        design = LoopDesign(
            genesis_id=genesis_id,
            objective="seeded:" + nonce,
            bindings=tuple(
                {"capability_id": c, "role": f"stage-{i}"}
                for i, c in enumerate(caps, start=1)
            ),
            rationale="seeded",
            ledger_sha256=hashlib.sha256(nonce.encode()).hexdigest(),
            registry_sha256=self.registry["registry_sha256"],
        )
        dledger.record(design, outcome=outcome)
        return design


class ConstructionTests(EvolutionSupport):

    def test_version_tag(self):
        self.assertEqual(
            DESIGN_EVOLUTION_VERSION, "cognitive_design_evolution_v1"
        )

    def test_rejects_missing_repo_root(self):
        with self.assertRaises(EvolutionError) as ctx:
            CognitiveDesignEvolutionV1(
                self._helpers_dir / "no" / "such"
            )
        self.assertIn("REPO_ROOT_MISSING", str(ctx.exception))


class EvolveTests(EvolutionSupport):

    def test_empty_ledger_yields_neutral_policy(self):
        policy = self.evolver.evolve(design_ledger=self._dledger())
        self.assertEqual(policy.banned, ())
        self.assertEqual(policy.preferred, ())
        self.assertEqual(policy.stats, ())
        self.assertEqual(len(policy.policy_sha256), 64)
        self.assertTrue(verify_policy(policy))

    def test_failed_design_bans_capabilities(self):
        dledger = self._dledger()
        self._design(dledger, "e", [f"{_HELPER_MODULE}:boom"],
                     DESIGN_OUTCOME_APPLIED_FAILED, "a")
        self._design(dledger, "e", [f"{_HELPER_MODULE}:answer"],
                     DESIGN_OUTCOME_APPLIED_OK, "b")
        policy = self.evolver.evolve(design_ledger=dledger)
        self.assertEqual(policy.banned, (f"{_HELPER_MODULE}:boom",))
        self.assertEqual(policy.preferred, (f"{_HELPER_MODULE}:answer",))

    def test_mixed_record_is_not_banned_and_still_boosted(self):
        # One success outweighs one failure for the ban rule (only
        # ALL-FAILED capabilities are banned), but the success still
        # boosts the capability into 'preferred'.
        dledger = self._dledger()
        self._design(dledger, "e", [f"{_HELPER_MODULE}:add_one"],
                     DESIGN_OUTCOME_APPLIED_OK, "a")
        self._design(dledger, "e", [f"{_HELPER_MODULE}:add_one"],
                     DESIGN_OUTCOME_APPLIED_FAILED, "b")
        policy = self.evolver.evolve(design_ledger=dledger)
        cid = f"{_HELPER_MODULE}:add_one"
        self.assertNotIn(cid, policy.banned)
        self.assertEqual(policy.preferred, (cid,))
        self.assertEqual(policy.stats, ((cid, 2, 1, 1),))

    def test_preferred_ranked_by_successes(self):
        dledger = self._dledger()
        self._design(dledger, "e", [f"{_HELPER_MODULE}:zero_one"],
                     DESIGN_OUTCOME_APPLIED_OK, "a")
        self._design(dledger, "e", [f"{_HELPER_MODULE}:answer"],
                     DESIGN_OUTCOME_APPLIED_OK, "b")
        self._design(dledger, "e", [f"{_HELPER_MODULE}:answer"],
                     DESIGN_OUTCOME_APPLIED_OK, "c")
        policy = self.evolver.evolve(design_ledger=dledger)
        self.assertEqual(
            policy.preferred,
            (f"{_HELPER_MODULE}:answer", f"{_HELPER_MODULE}:zero_one"),
        )

    def test_genesis_filter_scopes_the_policy(self):
        dledger = self._dledger()
        self._design(dledger, "alpha", [f"{_HELPER_MODULE}:boom"],
                     DESIGN_OUTCOME_APPLIED_FAILED, "a")
        self._design(dledger, "beta", [f"{_HELPER_MODULE}:answer"],
                     DESIGN_OUTCOME_APPLIED_OK, "b")
        scoped = self.evolver.evolve(
            design_ledger=dledger, genesis_id="alpha")
        self.assertEqual(scoped.banned, (f"{_HELPER_MODULE}:boom",))
        self.assertEqual(scoped.preferred, ())
        self.assertEqual(scoped.genesis_id, "alpha")
        full = self.evolver.evolve(design_ledger=dledger)
        self.assertEqual(full.banned, (f"{_HELPER_MODULE}:boom",))
        self.assertEqual(full.preferred, (f"{_HELPER_MODULE}:answer",))

    def test_invalid_ledger_and_genesis_id(self):
        for bad in (None, "ledger", 5):
            with self.assertRaises(EvolutionError) as ctx:
                self.evolver.evolve(design_ledger=bad)
            self.assertIn("INVALID_LEDGER", str(ctx.exception))
        for bad in ("", 5, True):
            with self.assertRaises(EvolutionError) as ctx:
                self.evolver.evolve(
                    design_ledger=self._dledger(), genesis_id=bad)
            self.assertIn("INVALID_GENESIS_ID", str(ctx.exception))

    def test_policy_deterministic_and_adapts_with_new_outcomes(self):
        dledger = self._dledger()
        p1 = self.evolver.evolve(design_ledger=dledger)
        p2 = self.evolver.evolve(design_ledger=dledger)
        self.assertEqual(p1.policy_sha256, p2.policy_sha256)
        self._design(dledger, "e", [f"{_HELPER_MODULE}:boom"],
                     DESIGN_OUTCOME_APPLIED_FAILED, "a")
        p3 = self.evolver.evolve(design_ledger=dledger)
        self.assertNotEqual(p1.policy_sha256, p3.policy_sha256)
        self.assertEqual(p3.banned, (f"{_HELPER_MODULE}:boom",))
        self.assertNotEqual(p1.ledger_sha256, p3.ledger_sha256)

    def test_ledger_sha_tracks_history_content(self):
        d1 = self._dledger("a.db")
        self._design(d1, "e", [f"{_HELPER_MODULE}:answer"],
                     DESIGN_OUTCOME_APPLIED_OK, "a")
        d2 = self._dledger("b.db")
        self._design(d2, "e", [f"{_HELPER_MODULE}:zero_one"],
                     DESIGN_OUTCOME_APPLIED_OK, "a")
        p1 = self.evolver.evolve(design_ledger=d1)
        p2 = self.evolver.evolve(design_ledger=d2)
        self.assertNotEqual(p1.ledger_sha256, p2.ledger_sha256)
        d1.close()
        d2.close()


class PolicyTests(EvolutionSupport):

    def test_policy_is_frozen(self):
        policy = self.evolver.evolve(design_ledger=self._dledger())
        with self.assertRaises(dataclasses.FrozenInstanceError):
            policy.banned = ("x",)  # type: ignore[misc]

    def test_tampered_policy_detected_fail_closed(self):
        dledger = self._dledger()
        self._design(dledger, "e", [f"{_HELPER_MODULE}:answer"],
                     DESIGN_OUTCOME_APPLIED_OK, "a")
        policy = self.evolver.evolve(design_ledger=dledger)
        self.assertTrue(verify_policy(policy))
        object.__setattr__(policy, "banned", ("x",))
        self.assertFalse(verify_policy(policy))
        with self.assertRaises(EvolutionError) as ctx:
            self.evolver.restrict_pool(policy, ["anything"])
        self.assertIn("TAMPERED_POLICY", str(ctx.exception))

    def test_restrict_pool_removes_banned_and_dedups(self):
        dledger = self._dledger()
        self._design(dledger, "e", [f"{_HELPER_MODULE}:boom"],
                     DESIGN_OUTCOME_APPLIED_FAILED, "a")
        policy = self.evolver.evolve(design_ledger=dledger)
        pool = self.evolver.restrict_pool(policy, [
            f"{_HELPER_MODULE}:answer",
            f"{_HELPER_MODULE}:boom",
            f"{_HELPER_MODULE}:answer",
            f"{_HELPER_MODULE}:boom",
            f"{_HELPER_MODULE}:zero_one",
        ])
        self.assertEqual(pool, [
            f"{_HELPER_MODULE}:answer",
            f"{_HELPER_MODULE}:zero_one",
        ])

    def test_restrict_pool_orders_preferred_first(self):
        dledger = self._dledger()
        self._design(dledger, "e", [f"{_HELPER_MODULE}:zero_one"],
                     DESIGN_OUTCOME_APPLIED_OK, "a")
        self._design(dledger, "e", [f"{_HELPER_MODULE}:answer"],
                     DESIGN_OUTCOME_APPLIED_OK, "b")
        policy = self.evolver.evolve(design_ledger=dledger)
        pool = self.evolver.restrict_pool(policy, [
            f"{_HELPER_MODULE}:add_one",
            f"{_HELPER_MODULE}:zero_one",
            f"{_HELPER_MODULE}:answer",
        ])
        self.assertEqual(pool, [
            f"{_HELPER_MODULE}:answer",
            f"{_HELPER_MODULE}:zero_one",
            f"{_HELPER_MODULE}:add_one",
        ])

    def test_restrict_pool_input_order_independent(self):
        dledger = self._dledger()
        self._design(dledger, "e", [f"{_HELPER_MODULE}:answer"],
                     DESIGN_OUTCOME_APPLIED_OK, "a")
        policy = self.evolver.evolve(design_ledger=dledger)
        ids = [f"{_HELPER_MODULE}:{n}"
               for n in ("add_one", "zero_one", "answer", "boom")]
        forward = self.evolver.restrict_pool(policy, ids)
        backward = self.evolver.restrict_pool(policy, list(reversed(ids)))
        self.assertEqual(forward, backward)
        self.assertEqual(forward[0], f"{_HELPER_MODULE}:answer")

    def test_restrict_pool_validation_errors(self):
        policy = self.evolver.evolve(design_ledger=self._dledger())
        for bad in (None, "policy", 5, LoopDesign):
            with self.assertRaises(EvolutionError) as ctx:
                self.evolver.restrict_pool(bad, ["a"])
            self.assertIn("INVALID_POLICY", str(ctx.exception))
        for bad in (None, "answer", 5, [""], [5], [None]):
            with self.assertRaises(EvolutionError) as ctx:
                self.evolver.restrict_pool(policy, bad)
            self.assertIn("INVALID_POOL", str(ctx.exception))


class MetaMetaWiredTests(EvolutionSupport):

    def test_meta_meta_loop_policy_closes_over_real_outcomes(self):
        gledger = self._gledger()
        dledger = self._dledger()
        # Round 1: the loop runs on the full pool; 'boom' fails (data).
        report1 = self.autoloop.run(
            genesis_id="evo",
            genesis_ledger=gledger,
            design_ledger=dledger,
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            cycles=3,
            registry=self.registry,
        )
        self.assertEqual(
            report1["outcomes"],
            ["VERIFIED_EXECUTED_OK", "VERIFIED_EXEC_FAILED",
             "VERIFIED_EXECUTED_OK"],
        )
        # The rule evolves from the real recorded outcomes.
        policy = self.evolver.evolve(design_ledger=dledger)
        self.assertIn(f"{_HELPER_MODULE}:boom", policy.banned)
        pool = self.evolver.restrict_pool(policy, [
            f"{_HELPER_MODULE}:answer",
            f"{_HELPER_MODULE}:add_one",
            f"{_HELPER_MODULE}:boom",
            f"{_HELPER_MODULE}:zero_one",
        ])
        self.assertNotIn(f"{_HELPER_MODULE}:boom", pool)
        # Round 2: the evolved rule drives the designer — no failures.
        report2 = self.autoloop.run(
            genesis_id="evo",
            genesis_ledger=gledger,
            design_ledger=dledger,
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            cycles=2,
            registry=self.registry,
            candidate_pool=pool,
        )
        self.assertEqual(
            report2["outcomes"], ["VERIFIED_EXECUTED_OK"] * 2)
        self.assertTrue(report2["all_executed_ok"])
        for cr in report2["cycle_reports"]:
            self.assertNotIn(
                f"{_HELPER_MODULE}:boom", cr["designed_bindings"])
        # The rule keeps adapting: new outcomes -> new policy sha.
        policy2 = self.evolver.evolve(design_ledger=dledger)
        self.assertNotEqual(
            policy2.policy_sha256, policy.policy_sha256)
        self.assertNotIn(
            f"{_HELPER_MODULE}:boom", policy2.preferred)
        gledger.close()
        dledger.close()

    def test_real_discovery_registry_end_to_end(self):
        # The policy is computed over a REAL section-5 registry and the
        # restricted pool stays inside the discovered world.
        repo = Path(tempfile.mkdtemp(prefix="evolution-repo-"))
        pkg = repo / "helpers"
        pkg.mkdir()
        (pkg / f"{_HELPER_MODULE}.py").write_text(
            _HELPER_ALPHA, encoding="utf-8")
        sys.path.insert(0, str(repo))
        self.addCleanup(sys.path.remove, str(repo))
        reg = CapabilityDiscoveryV1(repo, packages=("helpers",)).discover()
        self.assertGreater(len(reg["capabilities"]), 0)
        dledger = self._dledger("real.db")
        self._design(
            dledger, "real", [f"helpers.{_HELPER_MODULE}:boom"],
            DESIGN_OUTCOME_APPLIED_FAILED, "a")
        evolver = CognitiveDesignEvolutionV1(repo)
        policy = evolver.evolve(design_ledger=dledger)
        self.assertEqual(
            policy.banned, (f"helpers.{_HELPER_MODULE}:boom",))
        pool_ids = [c["capability_id"] for c in reg["capabilities"]]
        pool = evolver.restrict_pool(policy, pool_ids)
        self.assertNotIn(f"helpers.{_HELPER_MODULE}:boom", pool)
        self.assertLess(len(pool), len(pool_ids))
        dledger.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
P70TST
echo "$D1_SHA  $D1.new" | sha256sum -c - >/dev/null 2>&1 || { echo "070_MODULE_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new"; exit 1; }
echo "$D2_SHA  $D2.new" | sha256sum -c - >/dev/null 2>&1 || { echo "070_TESTS_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new"; exit 1; }
mv "$D1.new" "$D1"
mv "$D2.new" "$D2"
python tools/test_inventory.py | python3 -c "
import json, sys
d = json.load(sys.stdin)
t = d['totals']
ok = (t['files'] == 160 and t['tests'] == 1171 and t['mock_call_sites'] == 11)
if not ok:
    print('070_INVARIANT_FAIL: total=%d/%d/%d' % (t['files'], t['tests'], t['mock_call_sites']))
    sys.exit(1)
print('070_INVARIANT_OK: 160/1171/11 (cognitive step: +1 test file, +18 tests, the designer learns from its own decisions)')
" || { echo "070_INVARIANT_GATE_FAIL"; exit 1; }
echo "070_EVOLUTION_OK"
echo "070_APPLIED"
