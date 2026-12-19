"""Deterministic dependency graph over the governed evidence graph (P1).

Read-only: builds node -> refs adjacency, detects cycles, computes depth.
Produces no receipts and never writes to the graph or ledger.
"""
from __future__ import annotations

CHECKED_KINDS = ("CLAIM", "EVIDENCE", "SOURCE")
UNKNOWN_DEPTH = -1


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


class DependencyGraphValidator:
    """Read-only dependency graph validator over a governed evidence graph."""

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

    def _edges(self, idx):
        return [(nid, r) for nid in sorted(idx) for r in idx[nid][1] if r in idx]

    def _cycles(self, idx):
        color = {}
        cycles = []

        def dfs(nid, path):
            color[nid] = 1
            path.append(nid)
            for r in idx[nid][1]:
                if r not in idx:
                    continue
                c = color.get(r, 0)
                if c == 0:
                    dfs(r, path)
                elif c == 1:
                    start = path.index(r)
                    cyc = sorted(path[start:])
                    if cyc not in cycles:
                        cycles.append(cyc)
            path.pop()
            color[nid] = 2

        for nid in sorted(idx):
            if color.get(nid, 0) == 0:
                dfs(nid, [])
        return cycles

    def _depths(self, idx):
        memo = {}

        def d(nid, stack):
            if nid in memo:
                return memo[nid]
            if nid in stack:
                return 0
            deps = [r for r in idx[nid][1] if r in idx and r != nid]
            if not deps:
                memo[nid] = 0
            else:
                memo[nid] = 1 + max(d(r, stack | {nid}) for r in deps)
            return memo[nid]

        return {nid: d(nid, set()) for nid in idx}

    def report(self) -> dict:
        idx = self._index()
        edges = self._edges(idx)
        cycles = self._cycles(idx)
        depths = self._depths(idx)
        roots = [nid for nid in sorted(idx)
                 if not any(r in idx for r in idx[nid][1])]
        return {
            "nodes": len(idx),
            "edges": len(edges),
            "roots": roots,
            "cycles": cycles,
            "acyclic": not cycles,
            "max_depth": max(depths.values()) if depths else 0,
            "chain_valid": _chain_ok(self._graph),
        }

    def depth_of(self, node_id) -> int:
        idx = self._index()
        nid = str(node_id)
        if nid not in idx:
            return UNKNOWN_DEPTH
        return self._depths(idx).get(nid, UNKNOWN_DEPTH)
