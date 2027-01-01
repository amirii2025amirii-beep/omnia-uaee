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
