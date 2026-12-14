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


def build_mission_registry_index(
    *,
    mission_ids: list[str],
    topics: list[str],
    collective_memory: PersistentCollectiveMemory | None = None,
    envelope_store: PersistentExecutionEnvelopeStore | None = None,
    recovery_ledger: PersistentRecoveryLedgerStore | None = None,
) -> dict[str, Any]:
    unique_missions = sorted({str(m).strip() for m in mission_ids if str(m).strip()})
    unique_topics = sorted({str(t).strip() for t in topics if str(t).strip()})

    mission_summaries: list[dict[str, Any]] = []
    for mid in unique_missions:
        envs = envelope_store.list_by_mission(mid) if envelope_store is not None else []
        recs = recovery_ledger.list_by_mission(mid) if recovery_ledger is not None else []
        mission_summaries.append(
            {
                "mission_id": mid,
                "envelope_count": len(envs),
                "recovery_decision_count": len(recs),
            }
        )

    topic_summaries: list[dict[str, Any]] = []
    for top in unique_topics:
        items = collective_memory.list_by_topic(top) if collective_memory is not None else []
        topic_summaries.append(
            {
                "topic": top,
                "knowledge_count": len(items),
            }
        )

    index_core: dict[str, Any] = {
        "missions": mission_summaries,
        "topics": topic_summaries,
        "authorization": "DENIED",
        "verified": False,
        "epistemic_state": DEFAULT_EPISTEMIC_STATE,
    }
    index_bytes = json.dumps(
        index_core, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    index_core["registry_sha256"] = hashlib.sha256(index_bytes).hexdigest()
    return index_core
