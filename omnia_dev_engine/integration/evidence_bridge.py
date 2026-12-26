"""Phase 94F: UAEE evidence bridge — manifest-anchored, fail-closed.

Reads a UAEE inventory manifest (JSONL with kind/path/size/mtime/
sha256) and exposes evidence records with OMNIA epistemic status.
Nothing is copied; paths stay at their original locations. Every
record starts at UNKNOWN; SUPPORTED is granted only after a live
re-hash matches the manifest. Authorization is refused unless the
evidence is SUPPORTED AND explicit policy AND explicit human
approval exist (fail-closed, always).
"""
from __future__ import annotations

import hashlib
import json
import os

STATUS_UNKNOWN = "UNKNOWN"
STATUS_SUPPORTED = "SUPPORTED"

CLASS_EVIDENCE = "EVIDENCE"
CLASS_SENSITIVE = "EXCLUDED_SENSITIVE"
CLASS_THIRD_PARTY = "EXCLUDED_THIRD_PARTY"

EXCLUDED_SENSITIVE_MARKERS = (
    "uaee_btc", "btc_address_research", "wallet_candidates",
    "uaee_sensitive", "bluewallet", "/.ssh/", "wallet_report",
    # 94G3 policy extension (human-approved): non-UAEE top-level
    # BTC/wallet/tool names are hashed for coverage but stay
    # excluded from live hashing and SHARED_EVIDENCE.
    "capture_evidence", "save_audit", "check.sh", "chk.py",
    "complete_repos.txt", "repos_list.txt",
)
EXCLUDED_THIRD_PARTY_DIRS = ("uaee-wallet-research",)


class EvidenceBridgeError(Exception):
    """Fail-closed error codes for the evidence bridge."""


def _sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class EvidenceBridge:
    """Index-only bridge over a UAEE inventory manifest."""

    def __init__(self, manifest_path):
        self.manifest_path = manifest_path
        self._by_path = {}
        try:
            fh = open(manifest_path, "r", encoding="utf-8")
        except OSError:
            raise EvidenceBridgeError("MANIFEST_MISSING")
        with fh:
            for lineno, line in enumerate(fh, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    raise EvidenceBridgeError(
                        "MANIFEST_BAD_JSON:%d" % lineno)
                if not isinstance(rec, dict) or "path" not in rec:
                    raise EvidenceBridgeError(
                        "MANIFEST_ENTRY_BAD:%d" % lineno)
                if "/uaee_inventory/" in rec.get("path", ""):
                    continue
                self._by_path[rec["path"]] = rec
        if not self._by_path:
            raise EvidenceBridgeError("MANIFEST_EMPTY")

    def classify(self, path):
        p = str(path).lower()
        # third-party repo paths win over content markers: a wallet
        # app cloned under uaee-wallet-research is third-party source,
        # not our sensitive material (94F FIX: check order).
        if any(d in p for d in EXCLUDED_THIRD_PARTY_DIRS):
            return CLASS_THIRD_PARTY
        if any(m in p for m in EXCLUDED_SENSITIVE_MARKERS):
            return CLASS_SENSITIVE
        return CLASS_EVIDENCE

    def has(self, path):
        return str(path) in self._by_path

    def register(self, path):
        rec = self._by_path.get(str(path))
        if rec is None:
            raise EvidenceBridgeError("PATH_NOT_IN_MANIFEST")
        return {"path": rec["path"], "size": rec.get("size"),
                "manifest_sha256": rec.get("sha256"),
                "class": self.classify(rec["path"]),
                "status": STATUS_UNKNOWN}

    def verify(self, path):
        rec = self.register(path)
        if rec["class"] != CLASS_EVIDENCE:
            return dict(rec, hash_match=False)
        if not os.path.isfile(path):
            return dict(rec, hash_match=False)
        if rec["manifest_sha256"] and \
                _sha256_of(path) == rec["manifest_sha256"]:
            rec["status"] = STATUS_SUPPORTED
            rec["hash_match"] = True
        else:
            rec["hash_match"] = False
        return rec


def evaluate_authorization(status, policy_allows, human_approval):
    """Trust gate: ALLOW needs SUPPORTED + policy + human approval."""
    if status != STATUS_SUPPORTED:
        return {"decision": "DENY", "reason": "EVIDENCE_NOT_SUPPORTED"}
    if not policy_allows:
        return {"decision": "DENY", "reason": "POLICY_REFUSES"}
    if not human_approval:
        return {"decision": "DENY", "reason": "HUMAN_APPROVAL_MISSING"}
    return {"decision": "ALLOW", "reason": "ALL_GATES_PASSED"}
