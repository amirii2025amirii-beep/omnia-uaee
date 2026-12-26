"""Tests for Phase 95 federation (two-node, fail-closed)."""
import hashlib
import json

import pytest

from omnia_dev_engine.integration.federation import (
    FederationError, build_node_manifest, federate)


def _rec(path, sha):
    return {"kind": "NODE_DISCOVERY", "path": path,
            "size": 3, "mtime": 1.0, "sha256": sha}


def _write(path, recs):
    with open(path, "w", encoding="utf-8") as fh:
        for r in recs:
            fh.write(json.dumps(r) + "\n")
    return str(path)


def test_union_appends_new_paths(tmp_path):
    a = _write(tmp_path / "a.jsonl",
               [_rec("/x/1", "aa"), _rec("/x/2", "bb")])
    b = _write(tmp_path / "b.jsonl", [_rec("/y/9", "cc")])
    fed = str(tmp_path / "fed.jsonl")
    con = str(tmp_path / "con.jsonl")
    r = federate(a, b, fed, con)
    assert r["entries"] == 3
    assert r["appended"] == 1
    assert r["conflicts"] == []
    assert r["conflict_records"] == 0
    lines = [json.loads(x) for x in open(fed)]
    assert [x["path"] for x in lines] == ["/x/1", "/x/2",
                                          "/y/9"]
    assert open(con).read() == ""


def test_null_hash_upgraded_never_downgraded(tmp_path):
    a = _write(tmp_path / "a.jsonl",
               [_rec("/x/1", None), _rec("/x/2", "bb")])
    b = _write(tmp_path / "b.jsonl",
               [_rec("/x/1", "aa")])
    fed = str(tmp_path / "fed.jsonl")
    con = str(tmp_path / "con.jsonl")
    r = federate(a, b, fed, con)
    assert r["upgraded"] == 1
    assert r["conflicts"] == []
    lines = {x["path"]: x for x in
             (json.loads(l) for l in open(fed))}
    assert lines["/x/1"]["sha256"] == "aa"
    assert lines["/x/2"]["sha256"] == "bb"


def test_conflict_both_preserved_human_required(tmp_path):
    a = _write(tmp_path / "a.jsonl",
               [_rec("/x/1", "aa")])
    b = _write(tmp_path / "b.jsonl",
               [_rec("/x/1", "dd")])
    fed = str(tmp_path / "fed.jsonl")
    con = str(tmp_path / "con.jsonl")
    r = federate(a, b, fed, con)
    assert r["conflicts"] == ["/x/1"]
    assert r["conflict_records"] == 1
    rec = json.loads(open(con).read())
    assert rec["status"] == "CONFLICT"
    assert rec["node_a_sha256"] == "aa"
    assert rec["node_b_sha256"] == "dd"
    assert rec["resolution"] == "HUMAN_DECISION_REQUIRED"
    fed_rec = [json.loads(x) for x in open(fed)
               if json.loads(x)["path"] == "/x/1"][0]
    assert fed_rec["sha256"] == "aa"
    assert "95 CONFLICT" in fed_rec["note"]


def test_fail_closed_missing_and_existing(tmp_path):
    a = _write(tmp_path / "a.jsonl", [_rec("/x/1", "aa")])
    b = _write(tmp_path / "b.jsonl", [_rec("/y/9", "cc")])
    fed = str(tmp_path / "fed.jsonl")
    con = str(tmp_path / "con.jsonl")
    with pytest.raises(FederationError) as e:
        federate(str(tmp_path / "nope.jsonl"), b, fed, con)
    assert "NODE_A_MANIFEST_MISSING" in str(e.value)
    with pytest.raises(FederationError) as e:
        federate(a, str(tmp_path / "nope.jsonl"), fed, con)
    assert "NODE_B_MANIFEST_MISSING" in str(e.value)
    federate(a, b, fed, con)
    with pytest.raises(FederationError) as e:
        federate(a, b, fed, con)
    assert "FEDERAL_EXISTS_APPEND_ONLY" in str(e.value)
    with pytest.raises(FederationError) as e:
        federate(a, b, str(tmp_path / "f2.jsonl"), con)
    assert "CONFLICTS_EXISTS_APPEND_ONLY" in str(e.value)


def test_build_node_manifest(tmp_path):
    root = tmp_path / "root"
    (root / "sub").mkdir(parents=True)
    (root / "f1.txt").write_bytes(b"hello")
    (root / "sub" / "f2.txt").write_bytes(b"world")
    out = str(tmp_path / "nodeb.jsonl")
    r = build_node_manifest(str(root), out)
    assert r["entries"] == 2
    recs = {x["path"]: x for x in
            (json.loads(l) for l in open(out))}
    f1 = str(root / "f1.txt")
    assert recs[f1]["sha256"] == hashlib.sha256(
        b"hello").hexdigest()
    assert recs[f1]["kind"] == "NODE_DISCOVERY"
    with pytest.raises(FederationError) as e:
        build_node_manifest(str(root), out)
    assert "NODE_MANIFEST_EXISTS" in str(e.value)
    with pytest.raises(FederationError) as e:
        build_node_manifest(str(tmp_path / "gone"),
                            str(tmp_path / "n2.jsonl"))
    assert "NODE_ROOT_MISSING" in str(e.value)
