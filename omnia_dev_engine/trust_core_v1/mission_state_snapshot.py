from __future__ import annotations

import hashlib
import json
from typing import Any

from omnia_dev_engine.trust_core_v1.collective_orchestration import (
    PersistentCollectiveMemory,
)
from omnia_dev_engine.trust_core_v1.execution_envelope_store import (
    PersistentExecutionEnvelopeStore,
)
from omnia_dev_engine.trust_core_v1.external_attestation_hardening import (
    DEFAULT_EPISTEMIC_STATE,
)
from omnia_dev_engine.trust_core_v1.recovery_ledger_store import (
    PersistentRecoveryLedgerStore,
)


def build_mission_state_snapshot(
    *,
    mission_id: str,
    topic: str,
    collective_memory: PersistentCollectiveMemory | None = None,
    envelope_store: PersistentExecutionEnvelopeStore | None = None,
    recovery_ledger: PersistentRecoveryLedgerStore | None = None,
) -> dict[str, Any]:
    """Assemble a hash-sealed structural snapshot of mission state across persistent stores."""
    knowledge_entries = (
        collective_memory.list_by_topic(topic) if collective_memory is not None else []
    )
    envelopes = (
        envelope_store.list_by_mission(mission_id) if envelope_store is not None else []
    )
    recovery_decisions = (
        recovery_ledger.list_by_mission(mission_id) if recovery_ledger is not None else []
    )

    snapshot_core: dict[str, Any] = {
        "mission_id": mission_id,
        "topic": topic,
        "knowledge_count": len(knowledge_entries),
        "knowledge_digests": [
            str(item.get("knowledge_digest", "")) for item in knowledge_entries
        ],
        "envelope_count": len(envelopes),
        "envelope_sha256_list": [
            str(env.get("envelope_sha256", "")) for env in envelopes
        ],
        "recovery_decision_count": len(recovery_decisions),
        "recovery_sha256_list": [
            str(dec.get("recovery_sha256", "")) for dec in recovery_decisions
        ],
        "authorization": "DENIED",
        "verified": False,
        "epistemic_state": DEFAULT_EPISTEMIC_STATE,
    }
    snapshot_bytes = json.dumps(
        snapshot_core, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    snapshot_core["snapshot_sha256"] = hashlib.sha256(snapshot_bytes).hexdigest()
    return snapshot_core
