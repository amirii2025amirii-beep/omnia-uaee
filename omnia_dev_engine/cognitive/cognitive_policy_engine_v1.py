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
