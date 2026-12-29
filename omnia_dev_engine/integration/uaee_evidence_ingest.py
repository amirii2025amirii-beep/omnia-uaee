from __future__ import annotations

import hashlib
import json
import tempfile
from dataclasses import dataclass
from pathlib import Path

from omnia_dev_engine.integration.uaee_manifest_adapter import adapt_uaee_manifest
from omnia_dev_engine.trust_core_v1.evidence_registry import EvidenceRegistry
from omnia_dev_engine.trust_core_v1.universal_data_model import Evidence


@dataclass(frozen=True)
class EvidenceIngestSummary:
    total_seen: int
    accepted: int
    rejected: int
    registered: int
    registry_state: str


def ingest_uaee_evidence(
    repo_root: Path,
    limit: int | None = None,
    claim_id: str = "UAEE-ABSORPTION",
    provenance_id: str = "UAEE-FULL-ABSORPTION-BRIDGE",
    observed_at: str = "2026-12-29T00:00:00Z",
    valid_until: str = "2027-12-29T00:00:00Z",
) -> tuple[EvidenceRegistry, EvidenceIngestSummary]:
    registry = EvidenceRegistry()
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        merged = td_path / "merged.jsonl"
        rejected = td_path / "rejected.json"
        res = adapt_uaee_manifest(repo_root, merged, rejected)

        registered = 0
        for line in merged.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            rel_path = rec["path"]
            ev_id = "UAEE-EV-" + hashlib.sha256(f"{rel_path}:{rec['sha256']}".encode("utf-8")).hexdigest()[:16]
            ev = Evidence(
                evidence_id=ev_id,
                evidence_type="ARTIFACT_MANIFEST_ENTRY",
                content_hash=rec["sha256"],
                source_id=rel_path,
                claim_id=claim_id,
                observed_at=observed_at,
                collected_at=observed_at,
                schema_version="v1",
                valid_from=observed_at,
                valid_until=valid_until,
                provenance_id=provenance_id,
                integrity_status="HASH_PRESENT",
                verification_status="UNVERIFIED",
                metadata={"origin": rec.get("origin", "uaee_full_tree")},
            )
            registry.register_evidence(ev, note="ADAPTED_FROM_MANIFEST")
            registered += 1
            if limit is not None and registered >= limit:
                break

    summary = EvidenceIngestSummary(
        total_seen=res.total_seen,
        accepted=res.accepted_count,
        rejected=res.rejected_count,
        registered=registered,
        registry_state="UNVERIFIED_PENDING_ATTESTATION",
    )
    return registry, summary
