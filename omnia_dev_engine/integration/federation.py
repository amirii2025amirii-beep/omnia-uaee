"""Phase 95: federation - two-node manifest exchange on one device.

Decisions locked by the maintainer (Phase 95 planning):
(T) two simulated nodes - node A = the device main manifest,
    node B = an independent node manifest built over its own
    root; nodes exchange ONLY through hash-bearing manifest
    files, never through direct code imports.
(M) the merge rule is the existing merge_manifests_v2 (explicit
    conflict report, never a downgrade), writing a NEW
    append-only federal manifest.
(C) conflicts are never silently resolved: node A's version is
    preserved in the federal manifest with a CONFLICT note, the
    separate conflict ledger preserves BOTH hashes, and final
    resolution requires an explicit human decision.
Fail-closed throughout; no engine behavior changes.
"""
from __future__ import annotations

import hashlib
import json
import os

from omnia_dev_engine.integration.manifest_merge import (
    _load_jsonl, merge_manifests_v2)


class FederationError(Exception):
    """Fail-closed error codes for federation."""


def _sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_node_manifest(root, out_path):
    """Build an independent node manifest (JSONL) over a root.

    Every file is hashed live; records follow the manifest
    schema (kind/path/size/mtime/sha256). The output is new
    (never overwritten) and staged via a .part file so a crash
    cannot leave a partial manifest.
    """
    if not os.path.isdir(root):
        raise FederationError("NODE_ROOT_MISSING")
    if os.path.exists(out_path):
        raise FederationError("NODE_MANIFEST_EXISTS")
    recs = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            p = os.path.join(dirpath, name)
            try:
                st = os.stat(p)
                sha = _sha256_of(p)
            except OSError:
                raise FederationError("NODE_FILE_UNREADABLE")
            recs.append({"kind": "NODE_DISCOVERY",
                         "path": p,
                         "size": st.st_size,
                         "mtime": st.st_mtime,
                         "sha256": sha})
    tmp = out_path + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        for rec in recs:
            fh.write(json.dumps(rec) + "\n")
    os.replace(tmp, out_path)
    return {"entries": len(recs), "manifest": out_path,
            "sha256": _sha256_of(out_path)}


def _restore_node_a(federal_path, a_by_path, conflict_paths):
    """Decision C: on a conflicted path the federal manifest keeps
    node A's version (note-stamped); node B's version stays in
    the conflict ledger. Nothing is silently resolved."""
    lines = []
    with open(federal_path, "r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            rec = json.loads(line)
            if rec.get("path") in conflict_paths:
                base = a_by_path[rec["path"]]
                rec = dict(base,
                           note="95 CONFLICT node A preserved")
            lines.append(json.dumps(rec) + "\n")
    with open(federal_path, "w", encoding="utf-8") as fh:
        fh.writelines(lines)


def federate(node_a_manifest, node_b_manifest,
             federal_path, conflicts_path):
    """Federate two node manifests into a new federal manifest.

    Fail-closed: missing inputs, or existing outputs (append-only
    creation) abort. The conflict ledger is always written (even
    with zero lines) so 'no conflict' is itself a receipt.
    """
    if not os.path.isfile(node_a_manifest):
        raise FederationError("NODE_A_MANIFEST_MISSING")
    if not os.path.isfile(node_b_manifest):
        raise FederationError("NODE_B_MANIFEST_MISSING")
    if os.path.exists(federal_path):
        raise FederationError("FEDERAL_EXISTS_APPEND_ONLY")
    if os.path.exists(conflicts_path):
        raise FederationError("CONFLICTS_EXISTS_APPEND_ONLY")
    stats = merge_manifests_v2(node_a_manifest,
                               [node_b_manifest],
                               out_path=None)
    a_by_path = {}
    for rec in _load_jsonl(node_a_manifest):
        a_by_path[rec["path"]] = rec
    b_by_path = {}
    for rec in _load_jsonl(node_b_manifest):
        b_by_path[rec["path"]] = rec
    conflict_paths = set(stats["conflicts"])
    conflict_recs = []
    for path in stats["conflicts"]:
        conflict_recs.append({
            "phase": "95", "path": path,
            "status": "CONFLICT",
            "node_a_sha256":
                a_by_path.get(path, {}).get("sha256"),
            "node_b_sha256":
                b_by_path.get(path, {}).get("sha256"),
            "resolution": "HUMAN_DECISION_REQUIRED",
            "note": "both versions preserved; never silently "
                    "resolved (95 decision C)"})
    merge_manifests_v2(node_a_manifest, [node_b_manifest],
                       out_path=federal_path)
    if conflict_paths:
        _restore_node_a(federal_path, a_by_path,
                        conflict_paths)
    with open(conflicts_path, "w", encoding="utf-8") as fh:
        for rec in conflict_recs:
            fh.write(json.dumps(rec) + "\n")
    return {"phase": "95",
            "node_a": node_a_manifest,
            "node_b": node_b_manifest,
            "entries": stats["entries"],
            "upgraded": stats["upgraded"],
            "appended": stats["appended"],
            "conflicts": stats["conflicts"],
            "conflict_records": len(conflict_recs),
            "federal_path": federal_path,
            "federal_sha256": _sha256_of(federal_path),
            "conflicts_path": conflicts_path,
            "conflicts_sha256": _sha256_of(conflicts_path)}
