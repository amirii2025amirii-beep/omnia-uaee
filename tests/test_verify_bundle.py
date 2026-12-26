"""Tests for verify_bundle.py - the independent (engine-free) rehash
verifier. Manifests are built with the engine's build_node_manifest,
then verified by the independent script: engine builds, outsider
checks."""
import json
import os
import subprocess
import sys

import pytest

from omnia_dev_engine.integration.federation import build_node_manifest

import verify_bundle


def _make_tree(tmp_path, root_name="root"):
    root = tmp_path / root_name
    root.mkdir()
    (root / "a.txt").write_bytes(b"alpha")
    (root / "sub").mkdir()
    (root / "sub" / "b.txt").write_bytes(b"beta")
    (root / "c.txt").write_bytes(b"gamma")
    return root


def _build_manifest(tmp_path, root):
    out = str(tmp_path / "m.jsonl")
    r = build_node_manifest(str(root), out)
    assert r["entries"] == 3
    return out


def test_all_matched_green(tmp_path):
    root = _make_tree(tmp_path)
    m = _build_manifest(tmp_path, root)
    out = str(tmp_path / "r.json")
    rec = verify_bundle.verify([m], [], out)
    assert rec["counts"]["MATCHED"] == 3
    assert rec["fatal"] == 0
    assert rec["fail_closed_ok"] is True
    assert open(out).read().endswith("\n")


def test_tamper_detected_fail_closed(tmp_path):
    root = _make_tree(tmp_path)
    m = _build_manifest(tmp_path, root)
    (root / "a.txt").write_bytes(b"ALPHA-TAMPERED")
    rec = verify_bundle.verify([m], [], str(tmp_path / "r.json"))
    assert rec["counts"]["HASH_MISMATCH"] == 1
    assert rec["counts"]["MATCHED"] == 2
    assert rec["fail_closed_ok"] is False
    assert rec["problems"][0]["result"] == "HASH_MISMATCH"


def test_missing_file_fail_closed(tmp_path):
    root = _make_tree(tmp_path)
    m = _build_manifest(tmp_path, root)
    os.remove(root / "sub" / "b.txt")
    rec = verify_bundle.verify([m], [], str(tmp_path / "r.json"))
    assert rec["counts"]["MISSING"] == 1
    assert rec["fail_closed_ok"] is False


def test_null_sha_unverifiable_not_fatal(tmp_path):
    root = _make_tree(tmp_path)
    m = _build_manifest(tmp_path, root)
    with open(m, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"kind": "NODE_DISCOVERY",
                             "path": str(root / "d.txt"),
                             "size": None, "mtime": 1.0,
                             "sha256": None}) + "\n")
    rec = verify_bundle.verify([m], [], str(tmp_path / "r.json"))
    assert rec["counts"]["UNVERIFIABLE"] == 1
    assert rec["fatal"] == 0


def test_root_relocation_third_party_scenario(tmp_path):
    root = _make_tree(tmp_path)
    m = _build_manifest(tmp_path, root)
    copy_root = tmp_path / "copy"
    (copy_root / "sub").mkdir(parents=True)
    (copy_root / "a.txt").write_bytes(b"alpha")
    (copy_root / "sub" / "b.txt").write_bytes(b"beta")
    (copy_root / "c.txt").write_bytes(b"gamma")
    old = str(root)
    rec = verify_bundle.verify([m], [(old, str(copy_root))],
                               str(tmp_path / "r.json"))
    assert rec["counts"]["MATCHED"] == 3
    assert rec["fatal"] == 0


def _run(args, cwd):
    return subprocess.run([sys.executable, "verify_bundle.py"] + args,
                          cwd=cwd, capture_output=True, text=True)


def test_main_exit_codes(tmp_path):
    root = _make_tree(tmp_path)
    m = _build_manifest(tmp_path, root)
    out = str(tmp_path / "r.json")
    ok = _run(["--manifest", m, "--out", out], cwd=os.getcwd())
    assert ok.returncode == 0
    assert "VERIFY_BUNDLE_DONE" in ok.stdout
    (root / "c.txt").write_bytes(b"tampered")
    bad = _run(["--manifest", m, "--out", out], cwd=os.getcwd())
    assert bad.returncode == 1
    assert "VERIFY_BUNDLE_FAIL" in bad.stdout
