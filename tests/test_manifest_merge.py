"""Phase 94H tests: manifest merge + bridge interop."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, "/tmp/omnia")

from omnia_dev_engine.integration.evidence_bridge import (
    EvidenceBridge, STATUS_SUPPORTED, STATUS_UNKNOWN)
from omnia_dev_engine.integration.manifest_merge import (
    ManifestMergeError, merge_manifests,
    merge_manifests_v2)


def _tmpdir():
    return tempfile.mkdtemp(prefix="omnia94h-")


def _write_jsonl(path, records):
    with open(path, "w") as fh:
        for r in records:
            fh.write(json.dumps(r) + "\n")
    return path


class TestManifestMerge(unittest.TestCase):
    def test_upgrade_null_with_giant_hash(self):
        d = _tmpdir()
        base = _write_jsonl(d + "/base.jsonl", [
            {"kind": "file", "path": "/a", "size": 1,
             "sha256": "aa"},
            {"kind": "file", "path": "/big", "size": 9,
             "sha256": None},
        ])
        g1 = _write_jsonl(d + "/g1.jsonl", [
            {"path": "/big", "size": 9, "sha256": "bb",
             "note": "94G backfill"},
        ])
        out = d + "/merged.jsonl"
        stats = merge_manifests(base, [g1], out)
        self.assertEqual(stats["entries"], 2)
        self.assertEqual(stats["upgraded"], 1)
        self.assertEqual(stats["conflicts"], [])
        recs = [json.loads(l) for l in open(out) if l.strip()]
        self.assertEqual(recs[0]["sha256"], "aa")
        self.assertEqual(recs[1]["sha256"], "bb")

    def test_never_downgrades_existing_hash(self):
        d = _tmpdir()
        base = _write_jsonl(d + "/base.jsonl", [
            {"kind": "file", "path": "/a", "size": 1,
             "sha256": "aa"},
        ])
        g1 = _write_jsonl(d + "/g1.jsonl", [
            {"path": "/a", "size": 1, "sha256": "bb"},
        ])
        stats = merge_manifests(base, [g1])
        self.assertEqual(stats["upgraded"], 0)
        self.assertEqual(stats["conflicts"], ["/a"])

    def test_conflicting_giant_hashes_reported(self):
        d = _tmpdir()
        base = _write_jsonl(d + "/base.jsonl", [
            {"kind": "file", "path": "/big", "size": 9,
             "sha256": None},
        ])
        g1 = _write_jsonl(d + "/g1.jsonl", [
            {"path": "/big", "size": 9, "sha256": "bb"},
        ])
        g2 = _write_jsonl(d + "/g2.jsonl", [
            {"path": "/big", "size": 9, "sha256": "cc"},
        ])
        stats = merge_manifests(base, [g1, g2])
        self.assertEqual(stats["conflicts"], ["/big"])

    def test_missing_base_fails_closed(self):
        with self.assertRaises(ManifestMergeError) as ctx:
            merge_manifests("/no/base.jsonl", [])
        self.assertEqual(ctx.exception.args[0], "MANIFEST_MISSING")

    def test_bad_json_fails_closed(self):
        d = _tmpdir()
        p = d + "/bad.jsonl"
        open(p, "w").write("{oops}\n")
        with self.assertRaises(ManifestMergeError):
            merge_manifests(p, [])

    def test_no_out_path_still_returns_stats(self):
        d = _tmpdir()
        base = _write_jsonl(d + "/base.jsonl", [
            {"kind": "file", "path": "/a", "size": 1,
             "sha256": None},
        ])
        g1 = _write_jsonl(d + "/g1.jsonl", [
            {"path": "/a", "size": 1, "sha256": "aa"},
        ])
        stats = merge_manifests(base, [g1])
        self.assertEqual(stats["upgraded"], 1)


class TestBridgeInterop(unittest.TestCase):
    def test_merged_manifest_feeds_bridge(self):
        d = _tmpdir()
        ev = os.path.join(d, "giant.txt")
        open(ev, "w").write("X" * 100)
        import hashlib
        h = hashlib.sha256(open(ev, "rb").read()).hexdigest()
        base = _write_jsonl(d + "/base.jsonl", [
            {"kind": "file", "path": ev, "size": 100,
             "sha256": None},
        ])
        g1 = _write_jsonl(d + "/g1.jsonl", [
            {"path": ev, "size": 100, "sha256": h},
        ])
        out = d + "/merged.jsonl"
        merge_manifests(base, [g1], out)
        rec = EvidenceBridge(out).verify(ev)
        self.assertTrue(rec["hash_match"])
        self.assertEqual(rec["status"], STATUS_SUPPORTED)
        self.assertEqual(rec["manifest_sha256"], h)

    def test_unmerged_null_stays_unknown(self):
        d = _tmpdir()
        ev = os.path.join(d, "giant.txt")
        open(ev, "w").write("X" * 100)
        base = _write_jsonl(d + "/base.jsonl", [
            {"kind": "file", "path": ev, "size": 100,
             "sha256": None},
        ])
        rec = EvidenceBridge(base).verify(ev)
        self.assertEqual(rec["status"], STATUS_UNKNOWN)
        self.assertFalse(rec["hash_match"])


class TestManifestMergeV2(unittest.TestCase):
    def test_v2_appends_new_paths(self):
        d = _tmpdir()
        base = _write_jsonl(d + "/base.jsonl", [
            {"kind": "file", "path": "/a", "size": 1,
             "sha256": "aa"},
        ])
        g1 = _write_jsonl(d + "/g1.jsonl", [
            {"path": "/a", "size": 1, "sha256": "aa"},
            {"path": "/new", "size": 2, "sha256": "cc",
             "note": "94G2 backfill"},
        ])
        out = d + "/merged.jsonl"
        stats = merge_manifests_v2(base, [g1], out)
        self.assertEqual(stats["entries"], 2)
        self.assertEqual(stats["appended"], 1)
        self.assertEqual(stats["upgraded"], 0)
        self.assertEqual(stats["conflicts"], [])
        recs = [json.loads(l) for l in open(out) if l.strip()]
        self.assertEqual(recs[1]["path"], "/new")
        self.assertEqual(recs[1]["sha256"], "cc")

    def test_v2_upgrade_and_append(self):
        d = _tmpdir()
        base = _write_jsonl(d + "/base.jsonl", [
            {"kind": "file", "path": "/big", "size": 9,
             "sha256": None},
        ])
        g1 = _write_jsonl(d + "/g1.jsonl", [
            {"path": "/big", "size": 9, "sha256": "bb"},
            {"path": "/new", "size": 2, "sha256": "cc"},
        ])
        stats = merge_manifests_v2(base, [g1])
        self.assertEqual(stats["upgraded"], 1)
        self.assertEqual(stats["appended"], 1)
        self.assertEqual(stats["conflicts"], [])

    def test_v2_conflict_reported_no_downgrade(self):
        d = _tmpdir()
        base = _write_jsonl(d + "/base.jsonl", [
            {"kind": "file", "path": "/a", "size": 1,
             "sha256": "aa"},
        ])
        g1 = _write_jsonl(d + "/g1.jsonl", [
            {"path": "/a", "size": 1, "sha256": "bb"},
        ])
        stats = merge_manifests_v2(base, [g1])
        self.assertEqual(stats["conflicts"], ["/a"])
        self.assertEqual(stats["appended"], 0)

    def test_v2_appended_feeds_bridge(self):
        d = _tmpdir()
        ev = os.path.join(d, "new.txt")
        open(ev, "w").write("Y" * 50)
        import hashlib
        h = hashlib.sha256(open(ev, "rb").read()).hexdigest()
        base = _write_jsonl(d + "/base.jsonl", [
            {"kind": "file", "path": "/other", "size": 1,
             "sha256": "aa"},
        ])
        g1 = _write_jsonl(d + "/g1.jsonl", [
            {"path": ev, "size": 50, "sha256": h},
        ])
        out = d + "/merged.jsonl"
        merge_manifests_v2(base, [g1], out)
        rec = EvidenceBridge(out).verify(ev)
        self.assertEqual(rec["status"], STATUS_SUPPORTED)
        self.assertTrue(rec["hash_match"])


if __name__ == "__main__":
    unittest.main()
