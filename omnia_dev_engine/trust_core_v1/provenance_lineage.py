"""Deterministic provenance lineage over the governed evidence graph (P1).

Read-only: classifies claim -> evidence -> source support from refs.
Produces no receipts and never writes to the graph or ledger.
"""
from __future__ import annotations

CHECKED_KINDS = ("CLAIM", "EVIDENCE", "SOURCE")
LINEAGE_OK = "OK"
DANGLING_REF = "DANGLING_REF"
KIND_MISMATCH = "KIND_MISMATCH"
UNKNOWN = "UNKNOWN"

_EXPECTED_REF_KINDS = {
    "CLAIM": ("EVIDENCE", "SOURCE"),
    "EVIDENCE": ("SOURCE",),
    "SOURCE": (),
}


def _field(obj, name, default=None):
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _payload(node):
    if isinstance(node, dict) and isinstance(node.get("node"), dict):
        return node["node"]
    return node


def _chain_ok(graph) -> bool:
    fn = getattr(graph, "verify_chain", None)
    if not callable(fn):
        return True
    try:
        res = fn()
    except Exception:
        return False
    if isinstance(res, bool):
        return res
    if isinstance(res, dict):
        for key in ("valid", "chain_valid", "ok", "is_valid"):
            if key in res:
                return bool(res[key])
        return True
    return bool(res)


class ProvenanceLineageValidator:
    """Read-only provenance lineage validator over a governed evidence graph."""

    def __init__(self, graph, checked_kinds=CHECKED_KINDS) -> None:
        self._graph = graph
        self._kinds = tuple(checked_kinds)

    def _index(self) -> dict:
        idx = {}
        for kind in self._kinds:
            for entry in self._graph.nodes(kind):
                p = _payload(entry)
                nid = str(_field(p, "node_id", "") or "")
                if not nid:
                    continue
                refs = _field(p, "refs", ()) or ()
                idx[nid] = (kind, tuple(str(r) for r in refs))
        return idx

    def _status_of(self, idx, nid) -> str:
        kind, refs = idx[nid]
        if any(r not in idx for r in refs):
            return DANGLING_REF
        if any(r in idx and idx[r][0] not in _EXPECTED_REF_KINDS.get(kind, ()) for r in refs):
            return KIND_MISMATCH
        return LINEAGE_OK

    def report(self) -> dict:
        idx = self._index()
        referenced = set()
        for _kind, refs in idx.values():
            referenced.update(refs)
        dangling = []
        mismatch = []
        orphans = []
        claims = 0
        ok_claims = 0
        for nid in sorted(idx):
            kind, refs = idx[nid]
            status = self._status_of(idx, nid)
            if kind == "CLAIM":
                claims += 1
                if status == LINEAGE_OK:
                    ok_claims += 1
                elif status == DANGLING_REF:
                    dangling.append({"node_id": nid, "kind": kind,
                                     "missing": [r for r in refs if r not in idx]})
                else:
                    mismatch.append({"node_id": nid, "kind": kind,
                                     "bad": [r for r in refs
                                             if r in idx and idx[r][0] not in _EXPECTED_REF_KINDS.get(kind, ())]})
            elif nid not in referenced:
                orphans.append({"node_id": nid, "kind": kind})
        return {
            "checked": len(idx),
            "claims": claims,
            "ok_claims": ok_claims,
            "dangling": dangling,
            "kind_mismatch": mismatch,
            "orphans": orphans,
            "chain_valid": _chain_ok(self._graph),
        }

    def lineage_status(self, node_id) -> str:
        idx = self._index()
        nid = str(node_id)
        if nid not in idx:
            return UNKNOWN
        return self._status_of(idx, nid)
