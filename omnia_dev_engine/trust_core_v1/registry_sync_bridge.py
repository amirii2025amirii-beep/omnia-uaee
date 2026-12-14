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
from omnia_dev_engine.trust_core_v1.mission_registry_index import (
    build_mission_registry_index,
)
from omnia_dev_engine.trust_core_v1.mission_state_snapshot import (
    build_mission_state_snapshot,
)
from omnia_dev_engine.trust_core_v1.recovery_ledger_store import (
    PersistentRecoveryLedgerStore,
)


def build_synced_governance_view(
    *,
    active_mission_id: str,
    active_topic: str,
    mission_ids: list[str],
    topics: list[str],
    collective_memory: PersistentCollectiveMemory | None = None,
    envelope_store: PersistentExecutionEnvelopeStore | None = None,
    recovery_ledger: PersistentRecoveryLedgerStore | None = None,
) -> dict[str, Any]:
    snapshot = build_mission_state_snapshot(
        mission_id=active_mission_id,
        topic=active_topic,
        collective_memory=collective_memory,
        envelope_store=envelope_store,
        recovery_ledger=recovery_ledger,
    )
    registry = build_mission_registry_index(
        mission_ids=mission_ids,
        topics=topics,
        collective_memory=collective_memory,
        envelope_store=envelope_store,
        recovery_ledger=recovery_ledger,
    )
    synced_core: dict[str, Any] = {
        "active_mission_id": active_mission_id,
        "active_topic": active_topic,
        "mission_state_snapshot": snapshot,
        "mission_registry_index": registry,
        "authorization": "DENIED",
        "verified": False,
        "epistemic_state": DEFAULT_EPISTEMIC_STATE,
    }
    synced_bytes = json.dumps(
        synced_core, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    synced_core["sync_sha256"] = hashlib.sha256(synced_bytes).hexdigest()
    return synced_core
