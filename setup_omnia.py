"""Phase 96: one-command productization setup (OMNIA/UAEE).

Two modes (decisions locked by the maintainer 2026-12-26):
- default: engine self-verification with NO UAEE data required -
  full pytest suite (fail-closed on any failure) plus a
  synthetic end-to-end demo: manifest build -> UNKNOWN -> live
  rehash -> SUPPORTED -> authorization gate (DENY/DENY/ALLOW) ->
  two-node federation (append + zero conflicts).
- --full-audit: only when ~/uaee_inventory exists; re-runs the
  94P-style live re-evaluation sweep over the 94M provenance
  links and writes a fresh receipt. Fail-closed (AUDIT_
  DATA_MISSING) if the data is absent - a clean device cannot
  audit device-specific evidence; the onboarding doc states
  this boundary.
A setup receipt (JSON, mode 0600) is written to $HOME.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time

HOME = os.path.expanduser("~")
REPO = os.path.dirname(os.path.abspath(__file__))
INV = HOME + "/uaee_inventory"


class SetupError(Exception):
    """Fail-closed error codes for phase 96 setup."""


def _sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_env():
    if sys.version_info < (3, 10):
        raise SetupError("PYTHON_TOO_OLD")
    try:
        import pytest  # noqa: F401
    except ImportError:
        raise SetupError("PYTEST_MISSING: pip install pytest")


def run_pytest():
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "tests", "-q"],
        cwd=REPO, capture_output=True, text=True)
    out = (r.stdout or "").strip()
    tail = out.splitlines()[-1] if out else "no output"
    if r.returncode != 0:
        raise SetupError("PYTEST_FAILED: " + tail)
    return tail


def run_synthetic_demo(base):
    from omnia_dev_engine.integration.evidence_bridge import (
        EvidenceBridge, evaluate_authorization)
    from omnia_dev_engine.integration.federation import (
        build_node_manifest, federate)
    # Two independently built manifests over the same tree at
    # different times (mirrors the Phase 95 device scenario:
    # perfect overlap plus one genuinely new path).
    tree = os.path.join(base, "tree")
    os.makedirs(tree)
    for name, data in (("doc1.txt", b"alpha"),
                       ("doc2.txt", b"beta")):
        with open(os.path.join(tree, name), "wb") as fh:
            fh.write(data)
    man_a = build_node_manifest(
        tree, os.path.join(base, "manifest_a.jsonl"))
    with open(os.path.join(tree, "doc3.txt"), "wb") as fh:
        fh.write(b"gamma")
    man_b = build_node_manifest(
        tree, os.path.join(base, "manifest_b.jsonl"))
    if man_a["entries"] != 2 or man_b["entries"] != 3:
        raise SetupError("DEMO_MANIFEST_UNEXPECTED")
    fed = federate(man_a["manifest"], man_b["manifest"],
                   os.path.join(base, "federal.jsonl"),
                   os.path.join(base, "conflicts.jsonl"))
    if fed["appended"] != 1 or fed["conflicts"] != []:
        raise SetupError("DEMO_FEDERATION_UNEXPECTED")
    bridge = EvidenceBridge(man_a["manifest"])
    doc1 = os.path.join(tree, "doc1.txt")
    if not bridge.has(doc1):
        raise SetupError("DEMO_BRIDGE_UNEXPECTED")
    reg = bridge.register(doc1)
    ver = bridge.verify(doc1)
    if reg["status"] != "UNKNOWN" or \
            ver["status"] != "SUPPORTED" or \
            ver["hash_match"] is not True:
        raise SetupError("DEMO_BRIDGE_UNEXPECTED")
    deny_unknown = evaluate_authorization(
        "UNKNOWN", True, True)
    deny_no_policy = evaluate_authorization(
        "SUPPORTED", False, True)
    allow = evaluate_authorization("SUPPORTED", True, True)
    if deny_unknown["decision"] != "DENY" or \
            deny_no_policy["decision"] != "DENY" or \
            allow["decision"] != "ALLOW":
        raise SetupError("DEMO_GATE_UNEXPECTED")
    return {"manifest_a_entries": man_a["entries"],
            "federation": {"entries": fed["entries"],
                           "appended": fed["appended"],
                           "conflicts": fed["conflicts"]},
            "unknown_status": reg["status"],
            "supported_status": ver["status"],
            "hash_match": ver["hash_match"],
            "deny_unknown": deny_unknown["decision"],
            "deny_no_policy": deny_no_policy["decision"],
            "allow": allow["decision"]}


def run_full_audit():
    man = INV + "/manifest_merged3_20261226T140342.jsonl"
    links = INV + "/provenance_links_94M_20261226T200055.jsonl"
    for p in (man, links):
        if not os.path.isfile(p):
            raise SetupError("AUDIT_DATA_MISSING")
    from omnia_dev_engine.integration.evidence_bridge import (
        EvidenceBridge)
    from omnia_dev_engine.integration.provenance import (
        ProvenanceError, ProvenanceLedger)
    with open(links, "r", encoding="utf-8") as fh:
        recs = [json.loads(x) for x in fh if x.strip()]
    bridge = EvidenceBridge(man)
    ledger = ProvenanceLedger(bridge, links)
    counts = {}
    bad = []
    for rec in recs:
        did = rec["discovery_id"]
        try:
            r = ledger.evaluate(did)
        except ProvenanceError as e:
            bad.append([did, "EVAL_ERROR", str(e)])
            continue
        st = r["status"]
        counts[st] = counts.get(st, 0) + 1
        if st != "SUPPORTED":
            bad.append([did, st, r.get("reason", "-")])
    ts = time.strftime("%Y%m%dT%H%M%S")
    out = INV + "/evaluate_sweep_96_" + ts + ".json"
    if os.path.exists(out):
        raise SetupError("COLLISION_ABORT")
    receipt = {"phase": "96", "ts": ts, "input": links,
               "input_links": len(recs), "counts": counts,
               "not_supported": bad}
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(receipt, indent=1))
    os.chmod(out, 0o600)
    return {"receipt": out, "counts": counts,
            "bad": len(bad)}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    full_audit = "--full-audit" in argv
    check_env()
    ts = time.strftime("%Y%m%dT%H%M%S")
    receipt = {"phase": "96", "ts": ts,
               "python": sys.version.split()[0],
               "mode": "full-audit" if full_audit
                       else "self-verify"}
    receipt["pytest"] = run_pytest()
    demo_base = tempfile.mkdtemp(prefix="omnia_setup96_")
    receipt["demo"] = run_synthetic_demo(demo_base)
    if full_audit:
        receipt["audit"] = run_full_audit()
    out = HOME + "/omnia_setup_receipt_" + ts + ".json"
    if os.path.exists(out):
        raise SetupError("COLLISION_ABORT")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(receipt, indent=1))
    os.chmod(out, 0o600)
    print("PYTEST:", receipt["pytest"])
    print("DEMO:", json.dumps(receipt["demo"],
                              sort_keys=True))
    if full_audit:
        print("AUDIT:", receipt["audit"]["counts"])
    print("RECEIPT:", out)
    print("RECEIPT_SHA256:", _sha256_of(out))
    print("SETUP96_DONE")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SetupError as e:
        print("SETUP_FAIL:", e)
        sys.exit(1)
