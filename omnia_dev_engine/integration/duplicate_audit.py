"""Phase 94K: duplicate and missing classification over a merged
manifest. Read-only analysis, fail-closed loading. Policy: record
duplication is NOT discovery duplication — groups are reported
with all member paths preserved, nothing is merged or deleted
(audit condition 5)."""
import json
import os


class DuplicateAuditError(Exception):
    """Fail-closed error codes for duplicate auditing."""


def _load_entries(manifest_path):
    """Fail-closed loader. A record with a path but no sha256 is
    NOT corruption: it is an undigested record. It is counted
    (unhashed) and never classified, per UAEE policy."""
    if not os.path.isfile(manifest_path):
        raise DuplicateAuditError("MANIFEST_MISSING")
    hashed, unhashed = [], []
    with open(manifest_path, "r", encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                raise DuplicateAuditError(
                    "MANIFEST_BAD_JSON:%d" % lineno)
            if not isinstance(rec, dict) or not rec.get("path"):
                raise DuplicateAuditError(
                    "MANIFEST_ENTRY_BAD:%d" % lineno)
            if not rec.get("sha256"):
                unhashed.append(rec)
            else:
                hashed.append(rec)
    if not hashed and not unhashed:
        raise DuplicateAuditError("MANIFEST_EMPTY")
    return hashed, unhashed


def classify_duplicates(manifest_path, check_disk=False):
    hashed, unhashed = _load_entries(manifest_path)
    entries = hashed + unhashed
    by_sha = {}
    empty_files = 0
    for rec in hashed:
        if rec.get("size") == 0:
            empty_files += 1
            continue
        by_sha.setdefault(rec["sha256"], []).append(rec)
    groups = []
    for sha, members in sorted(by_sha.items(),
                               key=lambda kv: -len(kv[1])):
        if len(members) < 2:
            continue
        size = members[0].get("size", 0)
        groups.append({
            "sha256": sha,
            "size": size,
            "count": len(members),
            "paths": [m["path"] for m in members],
            "wasted_bytes": size * (len(members) - 1),
            "policy": "RECORD_DUPLICATION_ONLY",
        })
    by_path = {}
    for rec in hashed:
        by_path.setdefault(rec["path"], set()).add(
            rec["sha256"])
    path_conflicts = sorted(
        p for p, shas in by_path.items() if len(shas) > 1)
    missing = []
    dir_entries = 0
    if check_disk:
        for rec in entries:
            if not rec.get("sha256") and \
                    os.path.isdir(rec["path"]):
                dir_entries += 1
            elif not os.path.exists(rec["path"]):
                missing.append(rec["path"])
    return {
        "files": len(entries),
        "unhashed_entries": len(unhashed),
        "dir_entries": dir_entries,
        "duplicate_groups": len(groups),
        "duplicate_files": sum(g["count"] for g in groups),
        "wasted_bytes": sum(g["wasted_bytes"]
                            for g in groups),
        "empty_files": empty_files,
        "path_conflicts": path_conflicts,
        "missing_on_disk": missing,
        "groups": groups,
    }
