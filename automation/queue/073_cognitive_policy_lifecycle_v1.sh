#!/usr/bin/env bash
# 073 (self-contained): COGNITIVE STEP - POLICIES AGE, FORGET, AND
# RE-EARN THEIR KNOWLEDGE (policy lifecycle).
# omnia_dev_engine/cognitive/cognitive_policy_lifecycle_v1.py closes
# the one gap 072 left open: the evolved DesignPolicy was immortal
# and omniscient-forever - a ban earned in one world was trusted
# forever, even after the world changed (new modules, new
# capabilities, changed registry) and even after its evidence went
# stale. Three gates give the rule a LIFECYCLE:
#   1. LEASE (expiry)  issue / check / admit: a policy is admitted
#      to drive a run only inside a sha-pinned LEASE pinned to the
#      policy digest AND to world_digest (deterministic digest of
#      the capability set), with a ttl in cycles. check() is a pure
#      verdict: VALID (inside ttl, same world), EXPIRED (same world,
#      ttl used up - time to re-learn), STALE_WORLD (the world
#      changed - the policy must re-validate, not be trusted).
#   2. FORGETTING forget(policy): deliberate amnesia - the neutral
#      identity policy with the SAME genesis lineage but a fresh
#      ledger digest linked to the forgotten one; the loop
#      re-explores instead of trusting evidence-free bans.
#   3. RE-VALIDATION revalidate(old_policy, design_ledger):
#      recovery after a world change - a FRESH policy is evolved
#      from the CURRENT ledger and old knowledge survives only as
#      far as the new world re-earns it (a ban survives ONLY if the
#      current ledger records the failure again); the recovered
#      policy pins BOTH ledger digests (old + fresh), so recovery
#      is itself auditable.
# End-to-end: evolved loop run (071) -> evolve -> lease issued on
# the current world -> admit drives the next run; the registry
# grows -> STALE_WORLD -> forget -> revalidate over the new ledger
# -> a recovered policy whose bans are exactly what the new world
# re-earned -> its OWN fresh lease.
# Artifacts:
#   omnia_dev_engine/cognitive/cognitive_policy_lifecycle_v1.py
#   tests/test_cognitive_policy_lifecycle_v1.py  (23 tests)
# Tests prove: world_digest deterministic + order-independent +
# duplicate-insensitive + changes when the world changes + rejects
# invalid input, issue pins policy/world/ttl and is deterministic
# and frozen and rejects invalid/tampered policy, bad world digests
# and bad ttls, check VALID inside ttl, EXPIRED exactly at the ttl
# boundary, STALE_WORLD overrides ttl, rejects invalid/tampered
# leases and bad world/cycle inputs, admit returns the policy only
# when valid and hard-stops on EXPIRED / STALE_WORLD / lease-policy
# mismatch / tampering, forget returns a neutral lineage-linked
# policy deterministically and rejects invalid/tampered input,
# revalidate keeps only re-earned knowledge (ban re-earned stays,
# ban disproved by the new world is forgotten, empty new ledger ->
# neutral) with a both-digests audit chain, rejects invalid
# ledger/tampered old policy, and the FULL LIFECYCLE wired
# end-to-end over real evolved-loop runs: run -> evolve -> lease ->
# admitted run -> world grows -> STALE_WORLD -> forget ->
# revalidate -> recovered policy earns its own fresh lease.
# All .new files written AND checksum-gated BEFORE any mv; idempotent
# (073_ALREADY_PRESENT), partial-state guard like 042-072. Post-apply
# invariant gate: 163 files / 1228 tests / 11 mocks.
# Anchor: 77e98a0 (steps 042..072; 072 =
# cognitive_policy_engine_v1, the rule became a portable, shareable,
# self-tuning artifact).
D1="omnia_dev_engine/cognitive/cognitive_policy_lifecycle_v1.py"
D2="tests/test_cognitive_policy_lifecycle_v1.py"
D1_SHA="b2ff71d4e578261f5683436fb8d3eff6b091e2608668ef2df440d9ae94339b9a"
D2_SHA="698d631351cdaf1b8621f3d5053724ce3081e347252b997f5181d0f2e000c0c7"
if [ -f "$D1" ] && [ -f "$D2" ] && echo "$D1_SHA  $D1" | sha256sum -c - >/dev/null 2>&1 && echo "$D2_SHA  $D2" | sha256sum -c - >/dev/null 2>&1; then echo "073_ALREADY_PRESENT"; exit 0; fi
rm -f "$D1.new" "$D2.new"
if [ -f "$D1" ] || [ -f "$D2" ] || [ -f "$D1.new" ] || [ -f "$D2.new" ]; then echo "073_PARTIAL_STATE_FAIL_STOP"; exit 1; fi
cat > "$D1.new" <<'P73MOD'
"""Cognitive policy lifecycle v1 — the rule learns to age, forget, and
re-earn its knowledge (step 073).

Steps 068-072 built the full cognitive stack and turned the evolved
DesignPolicy into a portable, shareable, self-tuning artifact. But the
policy was still IMMORTAL and OMNISCIENT-FOREVER: a ban earned in one
world was trusted forever, even after the world changed (new modules,
new capabilities, changed registry) and even after its evidence went
stale. This step gives the rule a LIFECYCLE —
COGNITIVE_POLICY_LIFECYCLE_V1 with three gates:

    1. LEASE (expiry)   issue / check / admit
                        a policy is admitted to drive a run only
                        inside a sha-pinned LEASE: pinned to the policy
                        digest AND to the digest of the world it was
                        learned in (world_digest over the capability
                        set), with a ttl in cycles. check() is a pure,
                        deterministic verdict: VALID (inside ttl, same
                        world), EXPIRED (same world, ttl used up — time
                        to re-learn), STALE_WORLD (the world changed —
                        the policy must re-validate, not be trusted).
    2. FORGETTING       forget(policy)
                        deliberate amnesia: the neutral identity policy
                        with the SAME genesis lineage but a fresh
                        ledger digest linked to the forgotten one —
                        the loop re-explores instead of trusting bans
                        whose evidence is gone.
    3. RE-VALIDATION    revalidate(old_policy, design_ledger)
                        recovery after a world change: a FRESH policy is
                        evolved from the CURRENT ledger and the old
                        knowledge is admitted only as far as the new
                        world re-earns it — a ban survives ONLY if the
                        current ledger records the failure again; the
                        output pins BOTH ledger digests (old + fresh),
                        so recovery is itself auditable.

End-to-end: run the evolved loop (071) -> evolve -> issue a lease on the
current world -> admit drives the run; the registry grows -> STALE_WORLD
-> forget -> revalidate over the new ledger -> a recovered policy whose
bans are exactly what the new world re-earned.

- Deterministic: canonical JSON, sorted unions, pure check().
- Fail-closed: verify_lease / verify_policy recompute digests with
  hmac.compare_digest; tampered lease or policy is a hard stop; admit
  never returns an expired or stale policy.
- Zero runtime coupling (jarvis untouched); own modules only.
"""


from __future__ import annotations

import hashlib
import hmac
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from omnia_dev_engine.cognitive.cognitive_design_evolution_v1 import (
    DESIGN_EVOLUTION_VERSION,
    CognitiveDesignEvolutionV1,
    DesignPolicy,
    verify_policy,
)
from omnia_dev_engine.cognitive.cognitive_loop_designer_v1 import (
    PersistentDesignLedger,
)

POLICY_LIFECYCLE_VERSION = "cognitive_policy_lifecycle_v1"

LEASE_VALID = "VALID"
LEASE_EXPIRED = "EXPIRED"
LEASE_STALE_WORLD = "STALE_WORLD"

_HEX64 = re.compile(r"^[0-9a-f]{64}$")


class LifecycleError(Exception):
    pass


def _canonical(obj: Any) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def _is_hex64(value: Any) -> bool:
    return (
        isinstance(value, str)
        and _HEX64.match(value) is not None
    )


def world_digest(capability_ids: list[str] | tuple[str, ...]) -> str:
    """Deterministic digest of the world a policy was learned in.

    Order-independent and duplicate-insensitive: the digest is taken
    over the sorted set of capability ids, so the same world always
    yields the same digest and any change to the capability set
    yields a different one.
    """
    if (not isinstance(capability_ids, (list, tuple))
            or not capability_ids
            or any(
        not isinstance(cid, str) or not cid for cid in capability_ids
    )):
        raise LifecycleError("INVALID_WORLD")
    payload = sorted(set(capability_ids))
    return hashlib.sha256(_canonical(payload)).hexdigest()


@dataclass(frozen=True)
class PolicyLease:
    """A sha-pinned admission ticket for one policy in one world."""

    lease_version: str
    policy_sha256: str
    world_sha256: str
    ttl_cycles: int
    lease_sha256: str = field(default="")

    def __post_init__(self) -> None:
        object.__setattr__(self, "lease_sha256", _lease_sha256(self))

    def to_payload(self) -> dict[str, Any]:
        return {
            "lease_version": self.lease_version,
            "policy_sha256": self.policy_sha256,
            "world_sha256": self.world_sha256,
            "ttl_cycles": self.ttl_cycles,
        }


def _lease_sha256(lease: PolicyLease) -> str:
    return hashlib.sha256(_canonical(lease.to_payload())).hexdigest()


def verify_lease(lease: Any) -> bool:
    """Fail-closed digest re-verification (tamper detection)."""
    if not isinstance(lease, PolicyLease):
        return False
    try:
        expected = _lease_sha256(lease)
    except (TypeError, ValueError, AttributeError):
        return False
    return hmac.compare_digest(expected, lease.lease_sha256)


class CognitivePolicyLifecycleV1:
    """Expiry, deliberate forgetting, and re-validation for policies."""

    def __init__(self, repo_root: str | Path) -> None:
        root = Path(repo_root)
        if not root.is_dir():
            raise LifecycleError("REPO_ROOT_MISSING")
        self._repo_root = root

    # -- 1. lease (expiry) ------------------------------------------------

    def issue(
        self,
        policy: DesignPolicy,
        world_sha256: str,
        ttl_cycles: int,
    ) -> PolicyLease:
        if not isinstance(policy, DesignPolicy):
            raise LifecycleError("INVALID_POLICY")
        if not verify_policy(policy):
            raise LifecycleError("TAMPERED_POLICY")
        if not _is_hex64(world_sha256):
            raise LifecycleError("INVALID_WORLD_SHA")
        if not isinstance(ttl_cycles, int) or isinstance(
            ttl_cycles, bool
        ) or ttl_cycles < 1:
            raise LifecycleError("INVALID_TTL")
        return PolicyLease(
            lease_version=POLICY_LIFECYCLE_VERSION,
            policy_sha256=policy.policy_sha256,
            world_sha256=world_sha256,
            ttl_cycles=ttl_cycles,
        )

    def check(
        self,
        lease: PolicyLease,
        *,
        world_sha256: str,
        cycles_elapsed: int,
    ) -> str:
        """Pure verdict: VALID, EXPIRED (ttl used up) or STALE_WORLD."""
        if not isinstance(lease, PolicyLease):
            raise LifecycleError("INVALID_LEASE")
        if not verify_lease(lease):
            raise LifecycleError("TAMPERED_LEASE")
        if not _is_hex64(world_sha256):
            raise LifecycleError("INVALID_WORLD_SHA")
        if not isinstance(cycles_elapsed, int) or isinstance(
            cycles_elapsed, bool
        ) or cycles_elapsed < 0:
            raise LifecycleError("INVALID_CYCLES")
        if not hmac.compare_digest(
            world_sha256, lease.world_sha256
        ):
            return LEASE_STALE_WORLD
        if cycles_elapsed >= lease.ttl_cycles:
            return LEASE_EXPIRED
        return LEASE_VALID

    def admit(
        self,
        lease: PolicyLease,
        policy: DesignPolicy,
        *,
        world_sha256: str,
        cycles_elapsed: int,
    ) -> DesignPolicy:
        """Return the policy ONLY when its lease is VALID; else hard stop."""
        if not isinstance(lease, PolicyLease):
            raise LifecycleError("INVALID_LEASE")
        if not verify_lease(lease):
            raise LifecycleError("TAMPERED_LEASE")
        if not isinstance(policy, DesignPolicy):
            raise LifecycleError("INVALID_POLICY")
        if not verify_policy(policy):
            raise LifecycleError("TAMPERED_POLICY")
        if not hmac.compare_digest(
            policy.policy_sha256, lease.policy_sha256
        ):
            raise LifecycleError("POLICY_LEASE_MISMATCH")
        status = self.check(
            lease,
            world_sha256=world_sha256,
            cycles_elapsed=cycles_elapsed,
        )
        if status == LEASE_EXPIRED:
            raise LifecycleError("LEASE_EXPIRED")
        if status == LEASE_STALE_WORLD:
            raise LifecycleError("LEASE_STALE_WORLD")
        return policy

    # -- 2. forgetting ------------------------------------------------------

    def forget(self, policy: DesignPolicy) -> DesignPolicy:
        """Deliberate amnesia: neutral rule, lineage-linked ledger digest."""
        if not isinstance(policy, DesignPolicy):
            raise LifecycleError("INVALID_POLICY")
        if not verify_policy(policy):
            raise LifecycleError("TAMPERED_POLICY")
        lineage = hashlib.sha256(_canonical([
            policy.ledger_sha256,
            "forgotten",
        ])).hexdigest()
        return DesignPolicy(
            policy_version=DESIGN_EVOLUTION_VERSION,
            genesis_id=policy.genesis_id,
            banned=(),
            preferred=(),
            stats=(),
            ledger_sha256=lineage,
        )

    # -- 3. re-validation ---------------------------------------------------

    def revalidate(
        self,
        old_policy: DesignPolicy,
        *,
        design_ledger: PersistentDesignLedger,
    ) -> DesignPolicy:
        """Recover after a world change: only re-earned knowledge survives.

        A FRESH policy is evolved from the CURRENT ledger; the old
        policy contributes its identity (genesis lineage) and its
        ledger digest is pinned INTO the recovered policy's audit
        chain. Bans from the old world survive ONLY if the current
        ledger records the failure again.
        """
        if not isinstance(old_policy, DesignPolicy):
            raise LifecycleError("INVALID_POLICY")
        if not verify_policy(old_policy):
            raise LifecycleError("TAMPERED_POLICY")
        if not isinstance(design_ledger, PersistentDesignLedger):
            raise LifecycleError("INVALID_LEDGER")
        fresh = CognitiveDesignEvolutionV1(self._repo_root).evolve(
            design_ledger=design_ledger
        )
        recovered_ledger = hashlib.sha256(_canonical(sorted([
            old_policy.ledger_sha256,
            fresh.ledger_sha256,
        ]))).hexdigest()
        return DesignPolicy(
            policy_version=DESIGN_EVOLUTION_VERSION,
            genesis_id=old_policy.genesis_id,
            banned=fresh.banned,
            preferred=fresh.preferred,
            stats=fresh.stats,
            ledger_sha256=recovered_ledger,
        )
P73MOD
cat > "$D2.new" <<'P73TST'
"""Tests for cognitive_policy_lifecycle_v1 — policies age, forget,
and re-earn their knowledge (lease expiry + deliberate amnesia +
re-validation after a world change)."""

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
from omnia_dev_engine.cognitive.cognitive_evolved_autoloop_v1 import (
    CognitiveEvolvedAutoLoopV1,
)
from omnia_dev_engine.cognitive.cognitive_loop_designer_v1 import (
    DESIGN_OUTCOME_APPLIED_FAILED,
    DESIGN_OUTCOME_APPLIED_OK,
    LoopDesign,
    PersistentDesignLedger,
)
from omnia_dev_engine.cognitive.cognitive_policy_lifecycle_v1 import (
    LEASE_EXPIRED,
    LEASE_STALE_WORLD,
    LEASE_VALID,
    POLICY_LIFECYCLE_VERSION,
    CognitivePolicyLifecycleV1,
    LifecycleError,
    PolicyLease,
    verify_lease,
    world_digest,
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

_HELPER_MODULE = "omnia_policy_lifecycle_support_alpha"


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


class LifecycleSupport(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        helpers_dir = Path(self._tmp.name) / "helpers"
        helpers_dir.mkdir()
        (helpers_dir / f"{_HELPER_MODULE}.py").write_text(
            _HELPER_ALPHA, encoding="utf-8"
        )
        self._helpers_dir = helpers_dir
        self.lifecycle = CognitivePolicyLifecycleV1(helpers_dir)
        self.evolver = CognitiveDesignEvolutionV1(helpers_dir)
        self.evolved = CognitiveEvolvedAutoLoopV1(helpers_dir)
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

    def _world(self, names=("zero_one", "add_one", "answer", "boom")):
        return world_digest(
            [f"{_HELPER_MODULE}:{n}" for n in names]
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


class ConstructionTests(LifecycleSupport):

    def test_version_tag(self):
        self.assertEqual(
            POLICY_LIFECYCLE_VERSION, "cognitive_policy_lifecycle_v1"
        )

    def test_rejects_missing_repo_root(self):
        with self.assertRaises(LifecycleError) as ctx:
            CognitivePolicyLifecycleV1(
                self._helpers_dir / "no" / "such"
            )
        self.assertIn("REPO_ROOT_MISSING", str(ctx.exception))


class WorldDigestTests(LifecycleSupport):

    def test_world_digest_is_deterministic_and_order_independent(self):
        w1 = self._world()
        w2 = world_digest([
            f"{_HELPER_MODULE}:{n}"
            for n in ("boom", "answer", "add_one", "zero_one")
        ])
        w3 = world_digest([
            f"{_HELPER_MODULE}:boom",
            f"{_HELPER_MODULE}:boom",
            f"{_HELPER_MODULE}:answer",
            f"{_HELPER_MODULE}:add_one",
            f"{_HELPER_MODULE}:zero_one",
        ])
        self.assertEqual(w1, w2)
        self.assertEqual(w1, w3)
        self.assertEqual(len(w1), 64)

    def test_world_digest_changes_when_the_world_changes(self):
        before = self._world()
        after = self._world(
            names=("zero_one", "add_one", "answer", "boom", "extra")
        )
        self.assertNotEqual(before, after)

    def test_world_digest_rejects_invalid_input(self):
        for bad in (None, "world", 5, ["ok", ""], ["ok", 5], ()):
            with self.assertRaises(LifecycleError) as ctx:
                world_digest(bad)
            self.assertIn("INVALID_WORLD", str(ctx.exception))


class IssueTests(LifecycleSupport):

    def test_issue_pins_policy_world_and_ttl(self):
        policy = self._policy(rows=[
            (f"{_HELPER_MODULE}:boom", 1, 0, 1)], nonce="i")
        lease = self.lifecycle.issue(policy, self._world(), 3)
        self.assertIsInstance(lease, PolicyLease)
        self.assertEqual(
            lease.lease_version, POLICY_LIFECYCLE_VERSION)
        self.assertEqual(
            lease.policy_sha256, policy.policy_sha256)
        self.assertEqual(lease.world_sha256, self._world())
        self.assertEqual(lease.ttl_cycles, 3)
        self.assertTrue(verify_lease(lease))
        with self.assertRaises(dataclasses.FrozenInstanceError):
            lease.ttl_cycles = 9  # type: ignore[misc]

    def test_issue_is_deterministic(self):
        policy = self._policy(nonce="d")
        l1 = self.lifecycle.issue(policy, self._world(), 2)
        l2 = self.lifecycle.issue(policy, self._world(), 2)
        self.assertEqual(l1, l2)
        self.assertEqual(l1.lease_sha256, l2.lease_sha256)

    def test_issue_rejects_invalid_inputs(self):
        policy = self._policy(nonce="v")
        for bad in (None, "policy", 5):
            with self.assertRaises(LifecycleError) as ctx:
                self.lifecycle.issue(bad, self._world(), 2)
            self.assertIn("INVALID_POLICY", str(ctx.exception))
        tampered = self._policy(rows=[("x", 1, 1, 0)], nonce="t")
        object.__setattr__(tampered, "banned", ("y",))
        with self.assertRaises(LifecycleError) as ctx:
            self.lifecycle.issue(tampered, self._world(), 2)
        self.assertIn("TAMPERED_POLICY", str(ctx.exception))
        for bad_world in ("", "nothex", "0" * 63, "Z" * 64, 5, None):
            with self.assertRaises(LifecycleError) as ctx:
                self.lifecycle.issue(policy, bad_world, 2)
            self.assertIn("INVALID_WORLD_SHA", str(ctx.exception))
        for bad_ttl in (0, -1, "2", 1.5, None, True):
            with self.assertRaises(LifecycleError) as ctx:
                self.lifecycle.issue(policy, self._world(), bad_ttl)
            self.assertIn("INVALID_TTL", str(ctx.exception))


class CheckTests(LifecycleSupport):

    def _lease(self, ttl=2):
        return self.lifecycle.issue(
            self._policy(nonce="c"), self._world(), ttl)

    def test_check_valid_inside_ttl_same_world(self):
        self.assertEqual(
            self.lifecycle.check(
                self._lease(ttl=2), world_sha256=self._world(),
                cycles_elapsed=0),
            LEASE_VALID,
        )
        self.assertEqual(
            self.lifecycle.check(
                self._lease(ttl=2), world_sha256=self._world(),
                cycles_elapsed=1),
            LEASE_VALID,
        )

    def test_check_expired_exactly_at_ttl_boundary(self):
        self.assertEqual(
            self.lifecycle.check(
                self._lease(ttl=2), world_sha256=self._world(),
                cycles_elapsed=2),
            LEASE_EXPIRED,
        )
        self.assertEqual(
            self.lifecycle.check(
                self._lease(ttl=2), world_sha256=self._world(),
                cycles_elapsed=5),
            LEASE_EXPIRED,
        )

    def test_check_stale_world_overrides_ttl(self):
        self.assertEqual(
            self.lifecycle.check(
                self._lease(ttl=10),
                world_sha256=self._world(
                    names=("zero_one", "add_one", "answer",
                           "boom", "extra")),
                cycles_elapsed=0),
            LEASE_STALE_WORLD,
        )

    def test_check_rejects_invalid_and_tampered_leases(self):
        for bad in (None, "lease", 5):
            with self.assertRaises(LifecycleError) as ctx:
                self.lifecycle.check(
                    bad, world_sha256=self._world(),
                    cycles_elapsed=0)
            self.assertIn("INVALID_LEASE", str(ctx.exception))
        lease = self._lease()
        object.__setattr__(lease, "ttl_cycles", 99)
        with self.assertRaises(LifecycleError) as ctx:
            self.lifecycle.check(
                lease, world_sha256=self._world(), cycles_elapsed=0)
        self.assertIn("TAMPERED_LEASE", str(ctx.exception))
        self.assertFalse(verify_lease(lease))
        for bad_world in ("", "nothex", 5, None):
            with self.assertRaises(LifecycleError) as ctx:
                self.lifecycle.check(
                    self._lease(), world_sha256=bad_world,
                    cycles_elapsed=0)
            self.assertIn("INVALID_WORLD_SHA", str(ctx.exception))
        for bad_cycles in (-1, "1", 1.5, None, True):
            with self.assertRaises(LifecycleError) as ctx:
                self.lifecycle.check(
                    self._lease(), world_sha256=self._world(),
                    cycles_elapsed=bad_cycles)
            self.assertIn("INVALID_CYCLES", str(ctx.exception))


class AdmitTests(LifecycleSupport):

    def test_admit_returns_the_policy_when_valid(self):
        policy = self._policy(rows=[
            (f"{_HELPER_MODULE}:boom", 1, 0, 1)], nonce="a")
        lease = self.lifecycle.issue(policy, self._world(), 3)
        admitted = self.lifecycle.admit(
            lease, policy, world_sha256=self._world(),
            cycles_elapsed=0)
        self.assertEqual(admitted, policy)

    def test_admit_hard_stops_on_expired_and_stale_world(self):
        policy = self._policy(nonce="h")
        expired = self.lifecycle.issue(policy, self._world(), 1)
        with self.assertRaises(LifecycleError) as ctx:
            self.lifecycle.admit(
                expired, policy, world_sha256=self._world(),
                cycles_elapsed=1)
        self.assertIn("LEASE_EXPIRED", str(ctx.exception))
        stale = self.lifecycle.issue(policy, self._world(), 10)
        with self.assertRaises(LifecycleError) as ctx:
            self.lifecycle.admit(
                stale, policy,
                world_sha256=self._world(names=(
                    "zero_one", "add_one", "answer", "boom",
                    "grown")),
                cycles_elapsed=0)
        self.assertIn("LEASE_STALE_WORLD", str(ctx.exception))

    def test_admit_rejects_mismatch_and_tampering(self):
        policy = self._policy(nonce="m")
        other = self._policy(nonce="other")
        lease = self.lifecycle.issue(policy, self._world(), 3)
        with self.assertRaises(LifecycleError) as ctx:
            self.lifecycle.admit(
                lease, other, world_sha256=self._world(),
                cycles_elapsed=0)
        self.assertIn("POLICY_LEASE_MISMATCH", str(ctx.exception))
        tampered = self._policy(rows=[("x", 1, 1, 0)], nonce="t")
        object.__setattr__(tampered, "preferred", ("y",))
        with self.assertRaises(LifecycleError) as ctx:
            self.lifecycle.admit(
                lease, tampered, world_sha256=self._world(),
                cycles_elapsed=0)
        self.assertIn("TAMPERED_POLICY", str(ctx.exception))
        object.__setattr__(lease, "world_sha256", "0" * 64)
        with self.assertRaises(LifecycleError) as ctx:
            self.lifecycle.admit(
                lease, policy, world_sha256=self._world(),
                cycles_elapsed=0)
        self.assertIn("TAMPERED_LEASE", str(ctx.exception))


class ForgetTests(LifecycleSupport):

    def test_forget_returns_neutral_lineage_linked_policy(self):
        policy = self._policy(
            genesis="gen-x",
            rows=[(f"{_HELPER_MODULE}:boom", 1, 0, 1)],
            banned=[f"{_HELPER_MODULE}:boom"],
            nonce="f")
        forgotten = self.lifecycle.forget(policy)
        self.assertIsInstance(forgotten, DesignPolicy)
        self.assertEqual(forgotten.banned, ())
        self.assertEqual(forgotten.preferred, ())
        self.assertEqual(forgotten.stats, ())
        self.assertEqual(forgotten.genesis_id, "gen-x")
        self.assertEqual(
            forgotten.policy_version, DESIGN_EVOLUTION_VERSION)
        self.assertNotEqual(
            forgotten.ledger_sha256, policy.ledger_sha256)
        self.assertNotEqual(
            forgotten.policy_sha256, policy.policy_sha256)
        self.assertTrue(verify_policy(forgotten))

    def test_forget_is_deterministic(self):
        policy = self._policy(nonce="fd")
        f1 = self.lifecycle.forget(policy)
        f2 = self.lifecycle.forget(policy)
        self.assertEqual(f1, f2)
        expected_ledger = hashlib.sha256(_canonical([
            policy.ledger_sha256, "forgotten"])).hexdigest()
        self.assertEqual(f1.ledger_sha256, expected_ledger)

    def test_forget_rejects_invalid_and_tampered(self):
        for bad in (None, "policy", 5):
            with self.assertRaises(LifecycleError) as ctx:
                self.lifecycle.forget(bad)
            self.assertIn("INVALID_POLICY", str(ctx.exception))
        tampered = self._policy(rows=[("x", 1, 1, 0)], nonce="t")
        object.__setattr__(tampered, "stats", ())
        with self.assertRaises(LifecycleError) as ctx:
            self.lifecycle.forget(tampered)
        self.assertIn("TAMPERED_POLICY", str(ctx.exception))


class RevalidateTests(LifecycleSupport):

    def test_revalidate_keeps_only_re_earned_knowledge(self):
        old = self._policy(
            genesis="old-gen",
            rows=[(f"{_HELPER_MODULE}:boom", 1, 0, 1)],
            banned=[f"{_HELPER_MODULE}:boom"],
            nonce="old")
        # New world: boom fails AGAIN and answer succeeds.
        dledger = self._dledger()
        self._seed(dledger, ["boom"],
                   DESIGN_OUTCOME_APPLIED_FAILED, "r1")
        self._seed(dledger, ["answer"],
                   DESIGN_OUTCOME_APPLIED_OK, "r2")
        recovered = self.lifecycle.revalidate(
            old, design_ledger=dledger)
        self.assertEqual(
            recovered.banned, (f"{_HELPER_MODULE}:boom",))
        self.assertEqual(
            recovered.preferred, (f"{_HELPER_MODULE}:answer",))
        self.assertEqual(recovered.genesis_id, "old-gen")
        self.assertNotEqual(
            recovered.policy_sha256, old.policy_sha256)
        self.assertTrue(verify_policy(recovered))
        expected_ledger = hashlib.sha256(_canonical(sorted([
            old.ledger_sha256,
            self.evolver.evolve(
                design_ledger=dledger).ledger_sha256,
        ]))).hexdigest()
        self.assertEqual(recovered.ledger_sha256, expected_ledger)
        dledger.close()

    def test_revalidate_forgotten_ban_when_new_world_disproves_it(self):
        old = self._policy(
            genesis="old-gen",
            rows=[(f"{_HELPER_MODULE}:boom", 1, 0, 1)],
            banned=[f"{_HELPER_MODULE}:boom"],
            nonce="old")
        # New world: boom is recorded as a SUCCESS.
        dledger = self._dledger()
        self._seed(dledger, ["boom"],
                   DESIGN_OUTCOME_APPLIED_OK, "n1")
        recovered = self.lifecycle.revalidate(
            old, design_ledger=dledger)
        self.assertEqual(recovered.banned, ())
        self.assertIn(f"{_HELPER_MODULE}:boom", recovered.preferred)
        dledger.close()

    def test_revalidate_neutral_when_new_ledger_is_empty(self):
        old = self._policy(
            genesis="old-gen",
            rows=[(f"{_HELPER_MODULE}:boom", 1, 0, 1)],
            banned=[f"{_HELPER_MODULE}:boom"],
            nonce="old")
        dledger = self._dledger()
        recovered = self.lifecycle.revalidate(
            old, design_ledger=dledger)
        self.assertEqual(recovered.banned, ())
        self.assertEqual(recovered.preferred, ())
        self.assertEqual(recovered.stats, ())
        self.assertEqual(recovered.genesis_id, "old-gen")
        self.assertTrue(verify_policy(recovered))
        dledger.close()

    def test_revalidate_rejects_invalid_inputs(self):
        for bad in (None, "policy", 5):
            with self.assertRaises(LifecycleError) as ctx:
                self.lifecycle.revalidate(bad, design_ledger=None)
            self.assertIn("INVALID_POLICY", str(ctx.exception))
        tampered = self._policy(rows=[("x", 1, 1, 0)], nonce="t")
        object.__setattr__(tampered, "banned", ("y",))
        with self.assertRaises(LifecycleError) as ctx:
            self.lifecycle.revalidate(
                tampered, design_ledger=self._dledger())
        self.assertIn("TAMPERED_POLICY", str(ctx.exception))
        with self.assertRaises(LifecycleError) as ctx:
            self.lifecycle.revalidate(
                self._policy(nonce="l"), design_ledger="ledger")
        self.assertIn("INVALID_LEDGER", str(ctx.exception))


class WiredTests(LifecycleSupport):

    def test_full_lifecycle_closes_over_the_evolved_loop(self):
        reg = _make_registry([
            (_HELPER_MODULE, n, "function")
            for n in ("zero_one", "add_one", "answer", "boom")
        ])
        world_before = world_digest(
            [c["capability_id"] for c in reg["capabilities"]])
        g1 = self._gledger()
        d1 = self._dledger()
        run1 = self.evolved.run(
            genesis_id="lifecycle-loop",
            genesis_ledger=g1,
            design_ledger=d1,
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            cycles=2,
            registry=reg,
        )
        policy = self.evolver.evolve(design_ledger=d1)
        self.assertIn(self._cid("boom"), policy.banned)
        # LEASE: admit drives the next run while the world holds.
        lease = self.lifecycle.issue(policy, world_before, 2)
        admitted = self.lifecycle.admit(
            lease, policy, world_sha256=world_before,
            cycles_elapsed=1)
        self.assertEqual(admitted, policy)
        self.lifecycle.admit(
            lease, policy, world_sha256=world_before,
            cycles_elapsed=1)
        run2 = self.evolved.run(
            genesis_id="lifecycle-loop",
            genesis_ledger=g1,
            design_ledger=d1,
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            cycles=1,
            registry=reg,
            candidate_pool=self.evolver.restrict_pool(
                admitted, [c["capability_id"]
                           for c in reg["capabilities"]]),
        )
        self.assertEqual(run2["cycles_run"], 1)
        # The world grows -> the lease goes stale.
        grown_reg = _make_registry([
            (_HELPER_MODULE, n, "function")
            for n in ("zero_one", "add_one", "answer", "boom",
                      "extra")
        ])
        world_after = world_digest(
            [c["capability_id"] for c in grown_reg["capabilities"]])
        self.assertEqual(
            self.lifecycle.check(
                lease, world_sha256=world_after,
                cycles_elapsed=2),
            LEASE_STALE_WORLD,
        )
        with self.assertRaises(LifecycleError) as ctx:
            self.lifecycle.admit(
                lease, policy, world_sha256=world_after,
                cycles_elapsed=0)
        self.assertIn("LEASE_STALE_WORLD", str(ctx.exception))
        # FORGET + REVALIDATE: recovery in the grown world.
        forgotten = self.lifecycle.forget(policy)
        self.assertEqual(forgotten.banned, ())
        d2 = self._dledger("grown.db")
        self._seed(d2, ["boom"],
                   DESIGN_OUTCOME_APPLIED_FAILED, "g1")
        self._seed(d2, ["answer"],
                   DESIGN_OUTCOME_APPLIED_OK, "g2")
        recovered = self.lifecycle.revalidate(
            forgotten, design_ledger=d2)
        self.assertIn(self._cid("boom"), recovered.banned)
        self.assertIn(self._cid("answer"), recovered.preferred)
        self.assertEqual(recovered.genesis_id, policy.genesis_id)
        # The recovered policy earns its OWN fresh lease.
        lease2 = self.lifecycle.issue(recovered, world_after, 2)
        self.assertEqual(
            self.lifecycle.check(
                lease2, world_sha256=world_after,
                cycles_elapsed=0),
            LEASE_VALID,
        )
        g1.close()
        d1.close()
        d2.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
P73TST
echo "$D1_SHA  $D1.new" | sha256sum -c - >/dev/null 2>&1 || { echo "073_MODULE_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new"; exit 1; }
echo "$D2_SHA  $D2.new" | sha256sum -c - >/dev/null 2>&1 || { echo "073_TESTS_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new"; exit 1; }
mv "$D1.new" "$D1"
mv "$D2.new" "$D2"
python tools/test_inventory.py | python3 -c "
import json, sys
d = json.load(sys.stdin)
t = d['totals']
ok = (t['files'] == 163 and t['tests'] == 1228 and t['mock_call_sites'] == 11)
if not ok:
    print('073_INVARIANT_FAIL: total=%d/%d/%d' % (t['files'], t['tests'], t['mock_call_sites']))
    sys.exit(1)
print('073_INVARIANT_OK: 163/1228/11 (cognitive step: +23 tests, policies age, forget, and re-earn their knowledge)')
" || { echo "073_INVARIANT_GATE_FAIL"; exit 1; }
echo "073_POLICY_LIFECYCLE_OK"
echo "073_APPLIED"
