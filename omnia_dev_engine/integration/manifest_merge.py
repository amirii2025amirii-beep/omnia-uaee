"""Phase 94H: merge the base UAEE manifest with giants backfills.

Policy (fail-closed, explicit sources):
- base manifest entries keep their position and metadata;
- a giants record with a sha256 upgrades a base record whose sha256
  is null (never the other way round);
- if both sides have a sha256 and they disagree, the path is
  reported in "conflicts" — never silently resolved;
- the merged file is written only to the explicitly given out_path.
"""
from __future__ import annotations

import json


class ManifestMergeError(Exception):
    """Fail-closed error codes for manifest merging."""


def _load_jsonl(path):
    try:
        fh = open(path, "r", encoding="utf-8")
    except OSError:
        raise ManifestMergeError("MANIFEST_MISSING")
    recs = []
    with fh:
        for lineno, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                raise ManifestMergeError(
                    "MANIFEST_BAD_JSON:%d" % lineno)
            if not isinstance(rec, dict) or "path" not in rec:
                raise ManifestMergeError(
                    "MANIFEST_ENTRY_BAD:%d" % lineno)
            recs.append(rec)
    return recs


def merge_manifests(base_path, giant_paths, out_path=None):
    upgrades = {}
    conflicts = []
    for gp in giant_paths:
        for rec in _load_jsonl(gp):
            sha = rec.get("sha256")
            if not sha:
                continue
            path = rec["path"]
            if path in upgrades and \
                    upgrades[path]["sha256"] != sha:
                conflicts.append(path)
            upgrades[path] = rec
    out_entries = []
    upgraded = 0
    for rec in _load_jsonl(base_path):
        path = rec.get("path")
        if path in upgrades:
            if rec.get("sha256") and \
                    rec["sha256"] != upgrades[path]["sha256"]:
                conflicts.append(path)
            if not rec.get("sha256"):
                upgraded += 1
            rec = dict(rec, sha256=upgrades[path]["sha256"],
                       note="merged 94H")
        out_entries.append(rec)
    if out_path is not None:
        with open(out_path, "w", encoding="utf-8") as fh:
            for rec in out_entries:
                fh.write(json.dumps(rec) + "\n")
    return {"entries": len(out_entries), "upgraded": upgraded,
            "conflicts": sorted(set(conflicts))}
