from __future__ import annotations

import json
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from omnia_dev_engine.integration.manifest_merge import merge_manifests_v2

_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


@dataclass(frozen=True)
class ManifestAdapterResult:
    source_manifest: str
    merged_manifest: str
    rejected_report: str
    total_seen: int
    accepted_count: int
    rejected_count: int
    rejection_reasons: dict[str, int]
    merge_stats: dict[str, Any]


def _extract_path(rec: dict[str, Any]) -> str:
    for key in ("path", "relpath", "dst", "dest", "file"):
        val = rec.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip().lstrip("./")
    return ""


def _is_isolated_or_bundle(path: str) -> str | None:
    lowered = path.lower().replace("\\", "/")
    if "vault_isolated" in lowered or "uaee_vault_isolated" in lowered:
        return "VAULT_ISOLATED"
    if lowered.endswith(".bundle") or ".bundle/" in lowered:
        return "BUNDLE_ARTIFACT"
    return None


def adapt_uaee_manifest(
    repo_root: Path,
    out_merged_jsonl: Path,
    out_rejected_json: Path,
    source_manifest_rel: str = "ingestion/full_absorption_manifest.jsonl",
    base_manifest_jsonl: Path | None = None,
) -> ManifestAdapterResult:
    source_path = repo_root / source_manifest_rel
    if not source_path.exists():
        raise FileNotFoundError(f"Source manifest not found: {source_path}")

    accepted_records: list[dict[str, Any]] = []
    rejected_records: list[dict[str, Any]] = []
    reasons: dict[str, int] = {}

    def _reject(lineno: int, path: str, reason: str) -> None:
        reasons[reason] = reasons.get(reason, 0) + 1
        rejected_records.append({"line": lineno, "path": path, "reason": reason})

    with source_path.open("r", encoding="utf-8") as fh:
        for lineno, raw_line in enumerate(fh, 1):
            line = raw_line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                _reject(lineno, "", "BAD_JSON")
                continue
            if not isinstance(rec, dict):
                _reject(lineno, "", "NOT_OBJECT")
                continue

            path = _extract_path(rec)
            if not path:
                _reject(lineno, "", "MISSING_PATH")
                continue

            iso_reason = _is_isolated_or_bundle(path)
            if iso_reason:
                _reject(lineno, path, iso_reason)
                continue

            sha = rec.get("sha256")
            if not isinstance(sha, str) or not _SHA256_RE.match(sha.strip()):
                _reject(lineno, path, "INVALID_SHA256")
                continue

            normalized = dict(rec)
            normalized["path"] = path
            normalized["sha256"] = sha.strip().lower()
            normalized.setdefault("origin", "uaee_full_tree")
            accepted_records.append(normalized)

    out_merged_jsonl.parent.mkdir(parents=True, exist_ok=True)
    out_rejected_json.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmpdir:
        staged_giant = Path(tmpdir) / "uaee_clean.jsonl"
        with staged_giant.open("w", encoding="utf-8") as sf:
            for item in accepted_records:
                sf.write(json.dumps(item, ensure_ascii=False) + "\n")

        if base_manifest_jsonl is None:
            staged_base = Path(tmpdir) / "empty_base.jsonl"
            staged_base.write_text("", encoding="utf-8")
            base_arg = staged_base
        else:
            base_arg = base_manifest_jsonl

        merge_stats = merge_manifests_v2(
            base_path=base_arg,
            giant_paths=[staged_giant],
            out_path=out_merged_jsonl,
        )

    out_rejected_json.write_text(
        json.dumps(
            {
                "source_manifest": source_manifest_rel,
                "total_seen": len(accepted_records) + len(rejected_records),
                "accepted_count": len(accepted_records),
                "rejected_count": len(rejected_records),
                "reasons": reasons,
                "rejected": rejected_records,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    return ManifestAdapterResult(
        source_manifest=source_manifest_rel,
        merged_manifest=str(out_merged_jsonl),
        rejected_report=str(out_rejected_json),
        total_seen=len(accepted_records) + len(rejected_records),
        accepted_count=len(accepted_records),
        rejected_count=len(rejected_records),
        rejection_reasons=reasons,
        merge_stats=merge_stats,
    )
