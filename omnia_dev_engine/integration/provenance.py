"""Phase 94J: provenance linkage — every discovery connected to
its source files (path + hash + historical source). Append-only
ledger, fail-closed on every step. Condition 4 of the UAEE
global integration audit: discovery -> source file -> hash ->
history."""
import hashlib
import json
import os
import time

from omnia_dev_engine.integration.evidence_bridge import (
    EvidenceBridge, STATUS_SUPPORTED)


class ProvenanceError(Exception):
    """Fail-closed error codes for provenance linkage."""


def _sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class ProvenanceLedger:
    def __init__(self, bridge, links_path=None):
        self._bridge = bridge
        self._links_path = links_path
        self._links = {}
        if links_path and os.path.isfile(links_path):
            self._load(links_path)

    def _load(self, path):
        with open(path, "r", encoding="utf-8") as fh:
            for lineno, line in enumerate(fh, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    raise ProvenanceError(
                        "PROVENANCE_BAD_JSON:%d" % lineno)
                did = rec.get("discovery_id")
                if not did or did in self._links:
                    raise ProvenanceError(
                        "PROVENANCE_ENTRY_BAD:%d" % lineno)
                self._links[did] = rec

    def link(self, discovery_id, discovery_path,
             source_paths, note=""):
        if not discovery_id:
            raise ProvenanceError("PROVENANCE_ID_REQUIRED")
        if discovery_id in self._links:
            raise ProvenanceError("PROVENANCE_DUPLICATE_ID")
        if not source_paths:
            raise ProvenanceError("PROVENANCE_SOURCE_EMPTY")
        if not os.path.isfile(discovery_path):
            raise ProvenanceError(
                "PROVENANCE_DISCOVERY_MISSING")
        sources = []
        for sp in source_paths:
            if not self._bridge.has(sp):
                raise ProvenanceError(
                    "PROVENANCE_SOURCE_NOT_IN_MANIFEST")
            sources.append({"path": sp,
                            "class":
                            self._bridge.classify(sp)})
        rec = {
            "discovery_id": discovery_id,
            "discovery_path": discovery_path,
            "discovery_sha256": _sha256_of(discovery_path),
            "sources": sources,
            "note": note,
            "ts": time.strftime("%Y%m%dT%H%M%S",
                                time.gmtime()),
        }
        self._links[discovery_id] = rec
        if self._links_path:
            with open(self._links_path, "a",
                      encoding="utf-8") as fh:
                fh.write(json.dumps(rec) + "\n")
        return dict(rec)

    def record(self, discovery_id):
        return self._links.get(discovery_id)

    def evaluate(self, discovery_id):
        rec = self._links.get(discovery_id)
        if rec is None:
            raise ProvenanceError("PROVENANCE_ID_UNKNOWN")
        out = {"discovery_id": discovery_id,
               "sources": []}
        if not os.path.isfile(rec["discovery_path"]) or \
                _sha256_of(rec["discovery_path"]) != \
                rec["discovery_sha256"]:
            out["status"] = "DISCOVERY_CHANGED"
            out["reason"] = \
                "PROVENANCE_DISCOVERY_UNVERIFIED"
            return out
        ok = True
        for src in rec["sources"]:
            r = self._bridge.verify(src["path"])
            supported = (r["status"] == STATUS_SUPPORTED
                         and r["hash_match"])
            out["sources"].append({
                "path": src["path"],
                "class": src["class"],
                "status": r["status"]})
            if not supported:
                ok = False
        out["status"] = "SUPPORTED" if ok else "UNKNOWN"
        if not ok:
            out["reason"] = "PROVENANCE_SOURCES_UNVERIFIED"
        return out
