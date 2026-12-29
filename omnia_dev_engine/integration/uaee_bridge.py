from __future__ import annotations

import hashlib
import importlib.util
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class UaeeBridgeReport:
    repo_root: str
    manifest_records: int
    manifest_ok: int
    catalog_counts: dict[str, Any]
    core_loaded: bool
    core_symbols: list[str]
    sample_hash_verified: bool


def load_uaee_core(repo_root: Path) -> Any:
    core_path = repo_root / "ingestion/uaee_full_tree/src/uaee_core.py"
    if not core_path.exists():
        raise FileNotFoundError(f"uaee_core.py not found at {core_path}")
    spec = importlib.util.spec_from_file_location("uaee_core_native_bridge", core_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot create module spec for {core_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build_uaee_bridge_report(repo_root: Path | None = None) -> UaeeBridgeReport:
    root = repo_root or Path(__file__).resolve().parents[2]
    manifest_path = root / "ingestion/full_absorption_manifest.jsonl"
    catalog_path = root / "ingestion/uaee_catalog.json"

    total = 0
    ok_count = 0
    if manifest_path.exists():
        for line in manifest_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            total += 1
            rec = json.loads(line)
            if rec.get("ok"):
                ok_count += 1

    catalog_counts: dict[str, Any] = {}
    if catalog_path.exists():
        catalog_counts = json.loads(catalog_path.read_text(encoding="utf-8")).get("counts", {})

    core_mod = load_uaee_core(root)
    symbols = [name for name in dir(core_mod) if not name.startswith("_")]

    probe_text = "omnia-uaee-bridge-probe"
    expected_sha = hashlib.sha256(probe_text.encode("utf-8")).hexdigest()
    verified = False
    if hasattr(core_mod, "verify_content_hash"):
        verified = bool(core_mod.verify_content_hash(probe_text, expected_sha))
    elif hasattr(core_mod, "sha256_text"):
        verified = core_mod.sha256_text(probe_text) == expected_sha

    return UaeeBridgeReport(
        repo_root=str(root),
        manifest_records=total,
        manifest_ok=ok_count,
        catalog_counts=catalog_counts,
        core_loaded=True,
        core_symbols=symbols,
        sample_hash_verified=verified,
    )


if __name__ == "__main__":
    rep = build_uaee_bridge_report()
    print(json.dumps(rep.__dict__, ensure_ascii=False, indent=2))




def _project_manifest_for_bridge(manifest_path: Path, out_jsonl: Path) -> Path:
    out_jsonl.parent.mkdir(parents=True, exist_ok=True)
    projected = 0
    with manifest_path.open("r", encoding="utf-8") as src, out_jsonl.open("w", encoding="utf-8") as dst:
        for line in src:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            if not isinstance(rec, dict):
                continue
            path_val = (
                rec.get("path")
                or rec.get("relpath")
                or rec.get("dst")
                or rec.get("dest")
                or rec.get("file")
            )
            if not path_val:
                continue
            item = dict(rec)
            item["path"] = str(path_val)
            dst.write(json.dumps(item, ensure_ascii=False) + "\n")
            projected += 1
    if projected == 0:
        raise ValueError(f"No projectable records found in {manifest_path}")
    return out_jsonl



def record_bridge_provenance(
    repo_root: Path | None = None,
    links_path: Path | None = None,
    discovery_id: str = "UAEE-FULL-ABSORPTION-BRIDGE",
    max_sources: int = 5,
) -> dict[str, Any]:
    from omnia_dev_engine.integration.evidence_bridge import EvidenceBridge
    from omnia_dev_engine.integration.provenance import ProvenanceLedger

    root = repo_root or Path(__file__).resolve().parents[2]
    report = build_uaee_bridge_report(root)

    manifest_path = root / "ingestion/full_absorption_manifest.jsonl"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifest not found at {manifest_path}")

    bridge_manifest = (
        links_path.parent / "uaee_bridge_manifest.jsonl"
        if links_path is not None
        else root / "ingestion/.uaee_bridge_manifest.jsonl"
    )
    projected_path = _project_manifest_for_bridge(manifest_path, bridge_manifest)

    bridge = EvidenceBridge(projected_path)
    ledger = ProvenanceLedger(bridge, links_path=links_path)

    discovery_rel = "ingestion/uaee_catalog.json"
    candidates: list[str] = []
    with projected_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            rel = str(rec.get("path", ""))
            if not rel or "vault_isolated" in rel or rel.endswith(".bundle"):
                continue
            if bridge.has(rel) and (root / rel).is_file():
                candidates.append(rel)
                if len(candidates) >= max_sources:
                    break

    if not candidates:
        raise RuntimeError("No non-isolated manifest sources found for ProvenanceLedger.link")

    note = (
        f"bridge_ok={report.manifest_ok}/{report.manifest_records} "
        f"core_loaded={report.core_loaded} hash_ok={report.sample_hash_verified}"
    )
    ledger.link(discovery_id, discovery_rel, candidates, note=note)
    record_result = ledger.record(discovery_id)
    eval_result = ledger.evaluate(discovery_id)

    return {
        "discovery_id": discovery_id,
        "manifest_path": str(manifest_path.relative_to(root)),
        "projected_manifest": str(projected_path),
        "linked_sources": candidates,
        "record": record_result,
        "evaluate": eval_result,
    }
