#!/usr/bin/env bash
# 072 (self-contained): COGNITIVE STEP - THE RULE BECOMES A PORTABLE,
# SHAREABLE, SELF-TUNING ARTIFACT.
# omnia_dev_engine/cognitive/cognitive_policy_engine_v1.py gives the
# evolved DesignPolicy (070/071) three layers it did not have:
#   1. MEMORY   persist(policy, dir) / restore(dir): the sha-pinned
#      policy survives the process as a checksum-gated canonical-JSON
#      envelope on disk; restore recomputes the digest fail-closed -
#      missing/corrupt/tampered memory is a hard stop
#      (POLICY_MEMORY_MISSING / POLICY_MEMORY_CORRUPT /
#      TAMPERED_POLICY), never a guess.
#   2. FEDERATION merge(policies): deterministic fusion of policies
#      from DIFFERENT genesis_ids - stats summed per capability,
#      then the 070 rules recomputed over the union: a capability is
#      banned only if EVERY recording policy saw it fail; any
#      recorded success keeps it eligible and boosts it.
#      Order-independent: merge([A, B]) == merge([B, A]).
#   3. SELF-TUNING tune(policy): the loop's own success statistics
#      choose its cycle parameters deterministically: max_stages = 2
#      while the global ok-ratio >= 1/2, 1 below; objective_prefix
#      pinned to the policy digest (tuned-neutral when nothing is
#      recorded yet). The loop tunes its own depth from its own
#      outcomes.
# The three layers close over each other end-to-end: run the evolved
# loop (071) -> evolve -> persist -> restore in a FRESH engine ->
# merge with a sibling genesis's policy -> tune -> run the next loop
# with the tuned strategy (objective_prefix + max_stages verified in
# the cycle report). Same inputs -> same bytes -> same decisions.
# Artifacts:
#   omnia_dev_engine/cognitive/cognitive_policy_engine_v1.py
#   tests/test_cognitive_policy_engine_v1.py  (18 tests)
# Tests prove: persist/restore roundtrip across a FRESH engine with
# equal sha/banned/preferred/stats, deterministic persist bytes,
# persist rejects invalid/tampered policy and bad names,
# restore hard-stops on missing/corrupt/unknown-envelope memory and
# detects payload tampering via digest mismatch, merge requires
# verified non-empty policies, merge rules over SUMMED stats (banned
# only when every policy failed it; mixed stays preferred), merge is
# order-independent and deterministic with a fresh sha and derived
# ledger digest, tune defaults to tuned-neutral on empty stats,
# high ok-ratio keeps 2 stages, low ratio drops to 1, tune is
# deterministic + frozen + sha-pinned and rejects invalid/tampered
# input, and the FULL META CHAIN wired end-to-end: evolved loop run
# -> policy A -> persist -> fresh-engine restore -> merge with
# sibling genesis policy B -> tune -> next evolved run executes
# under the tuned strategy.
# All .new files written AND checksum-gated BEFORE any mv; idempotent
# (072_ALREADY_PRESENT), partial-state guard like 042-071. Post-apply
# invariant gate: 162 files / 1205 tests / 11 mocks.
# Anchor: abc1c66 (steps 042..071; 071 =
# cognitive_evolved_autoloop_v1, the meta-meta level closes inside
# the loop).
D1="omnia_dev_engine/cognitive/cognitive_policy_engine_v1.py"
D2="tests/test_cognitive_policy_engine_v1.py"
D1_SHA="3e6cfbe4eb7606c8c88cb483ac1a75f3309de5b8995a92106aa345d53043e4b7"
D2_SHA="fdacbe750a9a388de6855c2fac088781c722a677f2236a68efba3d4cb366dce0"
if [ -f "$D1" ] && [ -f "$D2" ] && echo "$D1_SHA  $D1" | sha256sum -c - >/dev/null 2>&1 && echo "$D2_SHA  $D2" | sha256sum -c - >/dev/null 2>&1; then echo "072_ALREADY_PRESENT"; exit 0; fi
rm -f "$D1.new" "$D2.new"
if [ -f "$D1" ] || [ -f "$D2" ] || [ -f "$D1.new" ] || [ -f "$D2.new" ]; then echo "072_PARTIAL_STATE_FAIL_STOP"; exit 1; fi
cat > "$D1.new" <<'P72MOD'
"""Cognitive policy engine v1 — the rule becomes a portable, shareable,
self-tuning artifact (step 072).

Steps 068-071 built the full cognitive stack: a designer (068), a loop
that calls it (069), recorded decisions as training data (070), and the
selection rule evolving INSIDE the loop (071). But the evolved
DesignPolicy still lived only inside one run: it was not persisted, not
shared between loops, and the loop's cycle parameters (objective prefix,
stage depth) were still fixed constants. This step makes the rule a
first-class artifact — COGNITIVE_POLICY_ENGINE_V1 with three layers:

    1. MEMORY      persist(policy, dir) / restore(dir)
                   the sha-pinned policy survives the process: a
                   checksum-gated JSON envelope on disk; restore
                   recomputes the digest fail-closed (a tampered or
                   corrupt memory file is a hard TAMPERED_POLICY /
                   POLICY_MEMORY_CORRUPT stop, never a guess).
    2. FEDERATION  merge(policies)
                   deterministic fusion of policies from DIFFERENT
                   genesis_ids: stats are summed per capability, then
                   the 070 rules are recomputed over the union —
                   a capability is banned only if EVERY recording
                   policy saw it fail; any recorded success keeps it
                   eligible and boosts it. Order-independent:
                   merge([A, B]) == merge([B, A]).
    3. SELF-TUNING tune(policy)
                   the loop's own success statistics choose its cycle
                   parameters deterministically: max_stages = 2 while
                   the global ok-ratio is >= 1/2, 1 once it drops
                   below; objective_prefix is pinned to the policy
                   digest. The loop tunes its own depth from its own
                   outcomes.

The three layers close over each other end-to-end: run the evolved
loop (071) -> evolve -> persist -> restore in a FRESH engine -> merge
with a sibling genesis's policy -> tune -> run the next loop with the
tuned strategy. Same inputs -> same bytes -> same decisions.

- Deterministic: canonical JSON, sorted unions, summed stats.
- Fail-closed: every boundary verifies with hmac.compare_digest;
  missing/corrupt/tampered memory is a hard stop.
- Zero runtime coupling (jarvis untouched); own modules only.
"""


from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from omnia_dev_engine.cognitive.cognitive_design_evolution_v1 import (
    DESIGN_EVOLUTION_VERSION,
    DesignPolicy,
    verify_policy,
)

POLICY_ENGINE_VERSION = "cognitive_policy_engine_v1"

_TUNED_NEUTRAL_PREFIX = "tuned-neutral"


class PolicyEngineError(Exception):
    pass


def _canonical(obj: Any) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


@dataclass(frozen=True)
class TunedStrategy:
    """Cycle parameters the loop chose from its own success statistics."""

    objective_prefix: str
    max_stages: int
    policy_sha256: str


class CognitivePolicyEngineV1:
    """Memory + federation + self-tuning for the loop's selection rule."""

    def __init__(self, repo_root: str | Path) -> None:
        root = Path(repo_root)
        if not root.is_dir():
            raise PolicyEngineError("REPO_ROOT_MISSING")
        self._repo_root = root

    # -- 1. memory ------------------------------------------------------

    def persist(
        self,
        policy: DesignPolicy,
        directory: str | Path,
        name: str = "design_policy.json",
    ) -> Path:
        if not isinstance(policy, DesignPolicy):
            raise PolicyEngineError("INVALID_POLICY")
        if not verify_policy(policy):
            raise PolicyEngineError("TAMPERED_POLICY")
        if not isinstance(name, str) or not name or "/" in name:
            raise PolicyEngineError("INVALID_NAME")
        target_dir = Path(directory)
        target_dir.mkdir(parents=True, exist_ok=True)
        payload = policy.to_payload()
        envelope = {
            "policy_memory_version": POLICY_ENGINE_VERSION,
            "policy_sha256": policy.policy_sha256,
            "policy": payload,
        }
        target = target_dir / name
        target.write_bytes(_canonical(envelope))
        return target

    def restore(
        self,
        directory: str | Path,
        name: str = "design_policy.json",
    ) -> DesignPolicy:
        if not isinstance(name, str) or not name or "/" in name:
            raise PolicyEngineError("INVALID_NAME")
        target = Path(directory) / name
        if not target.is_file():
            raise PolicyEngineError("POLICY_MEMORY_MISSING")
        try:
            envelope = json.loads(target.read_text(encoding="utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise PolicyEngineError(
                "POLICY_MEMORY_CORRUPT"
            ) from exc
        if (
            not isinstance(envelope, dict)
            or envelope.get("policy_memory_version")
            != POLICY_ENGINE_VERSION
            or not isinstance(envelope.get("policy_sha256"), str)
            or not isinstance(envelope.get("policy"), dict)
        ):
            raise PolicyEngineError("POLICY_MEMORY_CORRUPT")
        payload = envelope["policy"]
        try:
            policy = DesignPolicy(
                policy_version=payload["policy_version"],
                genesis_id=payload["genesis_id"],
                banned=tuple(payload["banned"]),
                preferred=tuple(payload["preferred"]),
                stats=tuple(
                    tuple(row) for row in payload["stats"]
                ),
                ledger_sha256=payload["ledger_sha256"],
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise PolicyEngineError(
                "POLICY_MEMORY_CORRUPT"
            ) from exc
        if not hmac.compare_digest(
            policy.policy_sha256, envelope["policy_sha256"]
        ) or not verify_policy(policy):
            raise PolicyEngineError("TAMPERED_POLICY")
        return policy

    # -- 2. federation ---------------------------------------------------

    def merge(
        self, policies: list[DesignPolicy] | tuple[DesignPolicy, ...]
    ) -> DesignPolicy:
        if not isinstance(policies, (list, tuple)) or not policies:
            raise PolicyEngineError("INVALID_POLICIES")
        for policy in policies:
            if not isinstance(policy, DesignPolicy):
                raise PolicyEngineError("INVALID_POLICIES")
            if not verify_policy(policy):
                raise PolicyEngineError("TAMPERED_POLICY")
        stats: dict[str, list[int]] = {}
        for policy in policies:
            for cid, uses, ok, failed in policy.stats:
                row = stats.setdefault(cid, [0, 0, 0])
                row[0] += uses
                row[1] += ok
                row[2] += failed
        banned = tuple(sorted(
            cid for cid, row in stats.items()
            if row[2] > 0 and row[1] == 0
        ))
        preferred = tuple(sorted(
            (cid for cid, row in stats.items() if row[1] > 0),
            key=lambda cid: (-stats[cid][1], cid),
        ))
        stat_rows = tuple(
            (cid, row[0], row[1], row[2])
            for cid, row in sorted(stats.items())
        )
        ledger_shas = sorted(p.ledger_sha256 for p in policies)
        merged_ledger = hashlib.sha256(
            _canonical(ledger_shas)
        ).hexdigest()
        return DesignPolicy(
            policy_version=DESIGN_EVOLUTION_VERSION,
            genesis_id="",
            banned=banned,
            preferred=preferred,
            stats=stat_rows,
            ledger_sha256=merged_ledger,
        )

    # -- 3. self-tuning ---------------------------------------------------

    def tune(self, policy: DesignPolicy) -> TunedStrategy:
        if not isinstance(policy, DesignPolicy):
            raise PolicyEngineError("INVALID_POLICY")
        if not verify_policy(policy):
            raise PolicyEngineError("TAMPERED_POLICY")
        total_uses = sum(row[1] for row in policy.stats)
        total_ok = sum(row[2] for row in policy.stats)
        if total_uses == 0:
            max_stages = 2
            objective_prefix = _TUNED_NEUTRAL_PREFIX
        else:
            max_stages = 2 if 2 * total_ok >= total_uses else 1
            objective_prefix = (
                "tuned-" + policy.policy_sha256[:12]
            )
        return TunedStrategy(
            objective_prefix=objective_prefix,
            max_stages=max_stages,
            policy_sha256=policy.policy_sha256,
        )
P72MOD
cat > "$D2.new" <<'P72TST'
"""Tests for cognitive_policy_engine_v1 — the rule becomes a portable,
shareable, self-tuning artifact (memory + federation + self-tuning)."""

import dataclasses
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from omnia_dev_engine.cognitive.cognitive_design_evolution_v1 import (
    DESIGN_EVOLUTION_VERSION,
    CognitiveDesignEvolutionV1,
    DesignPolicy,
    verify_policy,
)
from omnia_dev_engine.cognitive.cognitive_policy_engine_v1 import (
    POLICY_ENGINE_VERSION,
    CognitivePolicyEngineV1,
    PolicyEngineError,
    TunedStrategy,
)
from omnia_dev_engine.cognitive.cognitive_evolved_autoloop_v1 import (
    CognitiveEvolvedAutoLoopV1,
)
from omnia_dev_engine.cognitive.cognitive_loop_designer_v1 import (
    DESIGN_OUTCOME_APPLIED_FAILED,
    DESIGN_OUTCOME_APPLIED_OK,
    LoopDesign,
    PersistentDesignLedger,
)


def _canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


_HELPER_ALPHA = (
    "def zero_one():\n"
    "    return 1\n"
    "\n"
    "def add_one(x):\n"
    "    return x + 1\n"
    "\n"
    "def answer():\n"
    "    return 42\n"
    "\n"
    "def boom():\n"
    "    raise RuntimeError(\"boom-capability\")\n"
)

_HELPER_MODULE = "omnia_policy_engine_support_alpha"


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


class PolicyEngineSupport(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        helpers_dir = Path(self._tmp.name) / "helpers"
        helpers_dir.mkdir()
        (helpers_dir / f"{_HELPER_MODULE}.py").write_text(
            _HELPER_ALPHA, encoding="utf-8"
        )
        self._helpers_dir = helpers_dir
        self.engine = CognitivePolicyEngineV1(helpers_dir)
        self.evolver = CognitiveDesignEvolutionV1(helpers_dir)
        self.evolved = CognitiveEvolvedAutoLoopV1(helpers_dir)
        self.mem_dir = Path(self._tmp.name) / "memory"
        self.ledger_dir = Path(self._tmp.name) / "ledgers"
        self.ledger_dir.mkdir()

        root_tmp = Path(self._tmp.name) / "root"
        (root_tmp / "ws").mkdir(parents=True)
        self.allowed_root = str(root_tmp)
        self.workspace = str(root_tmp / "ws")

    def tearDown(self):
        self._tmp.cleanup()

    def _policy(self, genesis="g", rows=(), banned=(), preferred=(),
                nonce="n"):
        return DesignPolicy(
            policy_version=DESIGN_EVOLUTION_VERSION,
            genesis_id=genesis,
            banned=tuple(banned),
            preferred=tuple(preferred),
            stats=tuple(tuple(row) for row in rows),
            ledger_sha256=hashlib.sha256(nonce.encode()).hexdigest(),
        )

    def _dledger(self, name="design.db"):
        return PersistentDesignLedger(self.ledger_dir / name)

    def _gledger(self, name="genesis.db"):
        from omnia_dev_engine.cognitive.cognitive_genesis_v1 import (
            PersistentGenesisLedger,
        )
        return PersistentGenesisLedger(self.ledger_dir / name)

    def _cid(self, name):
        return f"{_HELPER_MODULE}:{name}"

    def _seed(self, dledger, caps, outcome, nonce):
        reg = _make_registry([
            (_HELPER_MODULE, n, "function")
            for n in ("zero_one", "add_one", "answer", "boom")
        ])
        design = LoopDesign(
            genesis_id="seeded",
            objective="seeded:" + nonce,
            bindings=tuple(
                {"capability_id": f"{_HELPER_MODULE}:{c}",
                 "role": f"stage-{i}"}
                for i, c in enumerate(caps, start=1)
            ),
            rationale="seeded",
            ledger_sha256=hashlib.sha256(nonce.encode()).hexdigest(),
            registry_sha256=reg["registry_sha256"],
        )
        dledger.record(design, outcome=outcome)


class ConstructionTests(PolicyEngineSupport):

    def test_version_tag(self):
        self.assertEqual(
            POLICY_ENGINE_VERSION, "cognitive_policy_engine_v1"
        )

    def test_rejects_missing_repo_root(self):
        with self.assertRaises(PolicyEngineError) as ctx:
            CognitivePolicyEngineV1(
                self._helpers_dir / "no" / "such"
            )
        self.assertIn("REPO_ROOT_MISSING", str(ctx.exception))


class MemoryTests(PolicyEngineSupport):

    def test_persist_restore_roundtrip_across_fresh_engine(self):
        dledger = self._dledger()
        self._seed(dledger, ["boom"],
                   DESIGN_OUTCOME_APPLIED_FAILED, "a")
        policy = self.evolver.evolve(design_ledger=dledger)
        path = self.engine.persist(policy, self.mem_dir)
        self.assertTrue(path.is_file())
        fresh = CognitivePolicyEngineV1(self._helpers_dir)
        restored = fresh.restore(self.mem_dir)
        self.assertEqual(
            restored.policy_sha256, policy.policy_sha256)
        self.assertEqual(restored.banned, policy.banned)
        self.assertEqual(restored.preferred, policy.preferred)
        self.assertEqual(restored.stats, policy.stats)
        self.assertTrue(verify_policy(restored))
        dledger.close()

    def test_persist_is_deterministic_bytes(self):
        policy = self._policy(
            rows=[(f"{_HELPER_MODULE}:answer", 1, 1, 0)],
            preferred=[f"{_HELPER_MODULE}:answer"], nonce="d")
        p1 = self.engine.persist(policy, self.mem_dir, "a.json")
        first = p1.read_bytes()
        p2 = self.engine.persist(policy, self.mem_dir, "a.json")
        self.assertEqual(p1, p2)
        self.assertEqual(first, p2.read_bytes())

    def test_persist_rejects_invalid_inputs(self):
        policy = self._policy(nonce="p")
        for bad in (None, "policy", 5):
            with self.assertRaises(PolicyEngineError) as ctx:
                self.engine.persist(bad, self.mem_dir)
            self.assertIn("INVALID_POLICY", str(ctx.exception))
        tampered = self._policy(rows=[("x", 1, 1, 0)], nonce="t")
        object.__setattr__(tampered, "banned", ("y",))
        with self.assertRaises(PolicyEngineError) as ctx:
            self.engine.persist(tampered, self.mem_dir)
        self.assertIn("TAMPERED_POLICY", str(ctx.exception))
        for bad_name in ("", "sub/dir.json", 5, None):
            with self.assertRaises(PolicyEngineError) as ctx:
                self.engine.persist(
                    policy, self.mem_dir, name=bad_name)
            self.assertIn("INVALID_NAME", str(ctx.exception))

    def test_restore_missing_memory_hard_stops(self):
        with self.assertRaises(PolicyEngineError) as ctx:
            self.engine.restore(self.mem_dir)
        self.assertIn("POLICY_MEMORY_MISSING", str(ctx.exception))
        with self.assertRaises(PolicyEngineError) as ctx:
            self.engine.restore(self.mem_dir, name="missing.json")
        self.assertIn("POLICY_MEMORY_MISSING", str(ctx.exception))

    def test_restore_rejects_corrupt_memory(self):
        policy = self._policy(nonce="c")
        self.engine.persist(policy, self.mem_dir, "c.json")
        (self.mem_dir / "c.json").write_bytes(b"{not json")
        with self.assertRaises(PolicyEngineError) as ctx:
            self.engine.restore(self.mem_dir, "c.json")
        self.assertIn("POLICY_MEMORY_CORRUPT", str(ctx.exception))
        envelope = {
            "policy_memory_version": "someone_else_v9",
            "policy_sha256": "0" * 64,
            "policy": {},
        }
        (self.mem_dir / "c.json").write_bytes(_canonical(envelope))
        with self.assertRaises(PolicyEngineError) as ctx:
            self.engine.restore(self.mem_dir, "c.json")
        self.assertIn("POLICY_MEMORY_CORRUPT", str(ctx.exception))
        envelope["policy_memory_version"] = POLICY_ENGINE_VERSION
        envelope["policy"] = {"policy_version": "x"}
        (self.mem_dir / "c.json").write_bytes(_canonical(envelope))
        with self.assertRaises(PolicyEngineError) as ctx:
            self.engine.restore(self.mem_dir, "c.json")
        self.assertIn("POLICY_MEMORY_CORRUPT", str(ctx.exception))

    def test_restore_detects_digest_mismatch_fail_closed(self):
        policy = self._policy(nonce="m")
        self.engine.persist(policy, self.mem_dir, "m.json")
        envelope = json.loads(
            (self.mem_dir / "m.json").read_text(encoding="utf-8"))
        envelope["policy"]["banned"] = ["evil:capability"]
        (self.mem_dir / "m.json").write_bytes(_canonical(envelope))
        with self.assertRaises(PolicyEngineError) as ctx:
            self.engine.restore(self.mem_dir, "m.json")
        self.assertIn("TAMPERED_POLICY", str(ctx.exception))


class MergeTests(PolicyEngineSupport):

    def test_merge_requires_verified_nonempty_policies(self):
        for bad in ([], (), "policies", 5):
            with self.assertRaises(PolicyEngineError) as ctx:
                self.engine.merge(bad)
            self.assertIn("INVALID_POLICIES", str(ctx.exception))
        with self.assertRaises(PolicyEngineError) as ctx:
            self.engine.merge(
                [self._policy(nonce="a"), "not-a-policy"])
        self.assertIn("INVALID_POLICIES", str(ctx.exception))
        tampered = self._policy(rows=[("x", 1, 1, 0)], nonce="t")
        object.__setattr__(tampered, "stats", ())
        with self.assertRaises(PolicyEngineError) as ctx:
            self.engine.merge([tampered])
        self.assertIn("TAMPERED_POLICY", str(ctx.exception))

    def test_merge_rules_over_summed_stats(self):
        a = self._policy(genesis="a", rows=[
            (f"{_HELPER_MODULE}:boom", 1, 0, 1),
            (f"{_HELPER_MODULE}:add_one", 1, 1, 0),
        ], nonce="a")
        b = self._policy(genesis="b", rows=[
            (f"{_HELPER_MODULE}:add_one", 1, 0, 1),
            (f"{_HELPER_MODULE}:answer", 1, 1, 0),
        ], nonce="b")
        merged = self.engine.merge([a, b])
        self.assertEqual(merged.banned,
                         (f"{_HELPER_MODULE}:boom",))
        self.assertEqual(
            merged.preferred,
            (f"{_HELPER_MODULE}:add_one",
             f"{_HELPER_MODULE}:answer"),
        )
        self.assertEqual(merged.stats, (
            (f"{_HELPER_MODULE}:add_one", 2, 1, 1),
            (f"{_HELPER_MODULE}:answer", 1, 1, 0),
            (f"{_HELPER_MODULE}:boom", 1, 0, 1),
        ))
        self.assertEqual(merged.genesis_id, "")
        self.assertTrue(verify_policy(merged))

    def test_merge_order_independent_and_deterministic(self):
        a = self._policy(genesis="a", rows=[
            (f"{_HELPER_MODULE}:boom", 1, 0, 1)], nonce="a")
        b = self._policy(genesis="b", rows=[
            (f"{_HELPER_MODULE}:answer", 2, 2, 0)], nonce="b")
        ab = self.engine.merge([a, b])
        ba = self.engine.merge([b, a])
        ab_again = self.engine.merge([a, b])
        self.assertEqual(ab.policy_sha256, ba.policy_sha256)
        self.assertEqual(ab.policy_sha256, ab_again.policy_sha256)

    def test_merge_creates_new_sha_and_ledger_digest(self):
        a = self._policy(genesis="a", rows=[
            (f"{_HELPER_MODULE}:answer", 1, 1, 0)], nonce="a")
        b = self._policy(genesis="b", rows=[
            (f"{_HELPER_MODULE}:zero_one", 1, 1, 0)], nonce="b")
        merged = self.engine.merge([a, b])
        self.assertNotEqual(
            merged.policy_sha256, a.policy_sha256)
        self.assertNotEqual(
            merged.policy_sha256, b.policy_sha256)
        expected_ledger = hashlib.sha256(_canonical(sorted(
            [a.ledger_sha256, b.ledger_sha256]))).hexdigest()
        self.assertEqual(merged.ledger_sha256, expected_ledger)


class TuneTests(PolicyEngineSupport):

    def test_tune_neutral_policy_defaults(self):
        strategy = self.engine.tune(self._policy(nonce="n"))
        self.assertEqual(strategy.max_stages, 2)
        self.assertEqual(strategy.objective_prefix, "tuned-neutral")
        self.assertEqual(
            strategy.policy_sha256,
            self._policy(nonce="n").policy_sha256,
        )

    def test_tune_high_ratio_keeps_two_stages(self):
        policy = self._policy(rows=[
            (f"{_HELPER_MODULE}:answer", 2, 2, 0),
            (f"{_HELPER_MODULE}:zero_one", 1, 1, 0),
        ], nonce="h")
        strategy = self.engine.tune(policy)
        self.assertEqual(strategy.max_stages, 2)
        self.assertEqual(
            strategy.objective_prefix,
            "tuned-" + policy.policy_sha256[:12],
        )

    def test_tune_low_ratio_drops_to_one_stage(self):
        policy = self._policy(rows=[
            (f"{_HELPER_MODULE}:answer", 4, 1, 3),
        ], nonce="l")
        strategy = self.engine.tune(policy)
        self.assertEqual(strategy.max_stages, 1)
        self.assertEqual(
            strategy.objective_prefix,
            "tuned-" + policy.policy_sha256[:12],
        )

    def test_tune_deterministic_frozen_and_sha_pinned(self):
        policy = self._policy(rows=[
            (f"{_HELPER_MODULE}:answer", 2, 2, 0)], nonce="f")
        s1 = self.engine.tune(policy)
        s2 = self.engine.tune(policy)
        self.assertEqual(s1, s2)
        self.assertIsInstance(s1, TunedStrategy)
        self.assertEqual(len(s1.policy_sha256), 64)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            s1.max_stages = 5  # type: ignore[misc]

    def test_tune_rejects_invalid_and_tampered(self):
        for bad in (None, "policy", 5):
            with self.assertRaises(PolicyEngineError) as ctx:
                self.engine.tune(bad)
            self.assertIn("INVALID_POLICY", str(ctx.exception))
        tampered = self._policy(rows=[("x", 1, 1, 0)], nonce="t")
        object.__setattr__(tampered, "preferred", ("y",))
        with self.assertRaises(PolicyEngineError) as ctx:
            self.engine.tune(tampered)
        self.assertIn("TAMPERED_POLICY", str(ctx.exception))


class WiredTests(PolicyEngineSupport):

    def test_engine_closes_the_full_meta_chain(self):
        # Genesis A: the evolved loop runs and boom fails -> policy A.
        reg = _make_registry([
            (_HELPER_MODULE, n, "function")
            for n in ("zero_one", "add_one", "answer", "boom")
        ])
        g1 = self._gledger("a-g.db")
        d1 = self._dledger("a-d.db")
        self.evolved.run(
            genesis_id="engine-a",
            genesis_ledger=g1,
            design_ledger=d1,
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            cycles=2,
            registry=reg,
        )
        policy_a = self.evolver.evolve(design_ledger=d1)
        self.assertIn(self._cid("boom"), policy_a.banned)
        # MEMORY: policy A survives into a fresh engine.
        self.engine.persist(policy_a, self.mem_dir)
        fresh = CognitivePolicyEngineV1(self._helpers_dir)
        restored = fresh.restore(self.mem_dir)
        self.assertEqual(
            restored.policy_sha256, policy_a.policy_sha256)
        # Sibling genesis B: its own policy (boom failed, answer ok).
        d2 = self._dledger("b-d.db")
        self._seed(d2, ["boom"],
                   DESIGN_OUTCOME_APPLIED_FAILED, "b1")
        self._seed(d2, ["answer"],
                   DESIGN_OUTCOME_APPLIED_OK, "b2")
        policy_b = self.evolver.evolve(design_ledger=d2)
        # FEDERATION: merge A + B deterministically.
        merged = self.engine.merge([restored, policy_b])
        self.assertIn(self._cid("boom"), merged.banned)
        self.assertIn(self._cid("answer"), merged.preferred)
        # SELF-TUNING: the merged stats choose the cycle parameters.
        strategy = self.engine.tune(merged)
        self.assertIn(strategy.max_stages, (1, 2))
        self.assertTrue(
            strategy.objective_prefix.startswith("tuned-"))
        # The tuned strategy drives the next real evolved run.
        run2 = self.evolved.run(
            genesis_id="engine-a",
            genesis_ledger=g1,
            design_ledger=d1,
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            cycles=1,
            registry=reg,
            objective_prefix=strategy.objective_prefix,
            max_stages=strategy.max_stages,
        )
        self.assertEqual(run2["cycles_run"], 1)
        self.assertTrue(
            run2["cycle_reports"][0]["objective"].startswith(
                strategy.objective_prefix))
        g1.close()
        d1.close()
        d2.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
P72TST
echo "$D1_SHA  $D1.new" | sha256sum -c - >/dev/null 2>&1 || { echo "072_MODULE_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new"; exit 1; }
echo "$D2_SHA  $D2.new" | sha256sum -c - >/dev/null 2>&1 || { echo "072_TESTS_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new"; exit 1; }
mv "$D1.new" "$D1"
mv "$D2.new" "$D2"
python tools/test_inventory.py | python3 -c "
import json, sys
d = json.load(sys.stdin)
t = d['totals']
ok = (t['files'] == 162 and t['tests'] == 1205 and t['mock_call_sites'] == 11)
if not ok:
    print('072_INVARIANT_FAIL: total=%d/%d/%d' % (t['files'], t['tests'], t['mock_call_sites']))
    sys.exit(1)
print('072_INVARIANT_OK: 162/1205/11 (cognitive step: +18 tests, the rule becomes a portable, shareable, self-tuning artifact)')
" || { echo "072_INVARIANT_GATE_FAIL"; exit 1; }
echo "072_POLICY_ENGINE_OK"
echo "072_APPLIED"
