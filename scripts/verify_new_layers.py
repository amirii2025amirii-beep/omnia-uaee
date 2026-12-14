from __future__ import annotations

import tempfile
from pathlib import Path

from omnia_dev_engine.trust_core_v1.drift_recovery_bridge import DriftRecoveryController
from omnia_dev_engine.trust_core_v1.governance_lineage_summary import (
    build_governance_lineage_summary,
)
from omnia_dev_engine.trust_core_v1.lineage_audit_hook import (
    attach_lineage_summary_to_bundle,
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
from omnia_dev_engine.trust_core_v1.registry_sync_bridge import (
    build_synced_governance_view,
)


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        ledger = PersistentRecoveryLedgerStore(Path(tmp) / "recovery_test.sqlite")
        try:
            dec = DriftRecoveryController().evaluate_drift(
                mission_id="m-check-01",
                checkpoint_sha256="0" * 64,
                collective_synthesis={"conflict_detected": True, "origin_warnings": ["w1"]},
                attestation_evaluation={"pipeline_accepted": False},
            )
            rec_sha = ledger.record_decision(dec)
            snap = build_mission_state_snapshot(
                mission_id="m-check-01",
                topic="governance-check",
                recovery_ledger=ledger,
            )
            reg = build_mission_registry_index(
                mission_ids=["m-check-01"],
                topics=["governance-check"],
                recovery_ledger=ledger,
            )
            synced = build_synced_governance_view(
                active_mission_id="m-check-01",
                active_topic="governance-check",
                mission_ids=["m-check-01"],
                topics=["governance-check"],
                recovery_ledger=ledger,
            )
            lineage = build_governance_lineage_summary(
                mission_id="m-check-01",
                recovery_sha256_list=[rec_sha],
                snapshot_sha256=snap["snapshot_sha256"],
                registry_sha256=reg["registry_sha256"],
                sync_sha256=synced["sync_sha256"],
                bundle_sha256="1" * 64,
            )
            hooked = attach_lineage_summary_to_bundle(
                bundle={"orchestration": {"envelope_sha256_list": ["2" * 64]}, "bundle_sha256": "1" * 64},
                mission_id="m-check-01",
                recovery_sha256_list=[rec_sha],
                snapshot_sha256=snap["snapshot_sha256"],
                registry_sha256=reg["registry_sha256"],
                sync_sha256=synced["sync_sha256"],
            )
            assert dec["recovery_action"] == "ROLLBACK_TO_CHECKPOINT"
            assert dec["authorization"] == "DENIED"
            assert dec["verified"] is False
            assert len(rec_sha) == 64 and len(lineage["lineage_sha256"]) == 64
            assert len(hooked["bundle_sha256"]) == 64 and hooked["bundle_sha256"] != "1" * 64
            assert synced["authorization"] == "DENIED" and synced["verified"] is False
            print("OK: all new governance layers verified cleanly.")
        finally:
            ledger.close()


if __name__ == "__main__":
    main()
