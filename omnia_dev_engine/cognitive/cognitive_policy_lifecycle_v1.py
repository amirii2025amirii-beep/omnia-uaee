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
