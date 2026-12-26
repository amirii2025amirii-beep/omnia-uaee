"""Phase 94K tests: duplicate classification (condition 5)."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, "/tmp/omnia")

from omnia_dev_engine.integration.duplicate_audit import (
    DuplicateAuditError, classify_duplicates)


def _tmpdir():
    return tempfile.mkdtemp(prefix="omnia94k-")


def _write_jsonl(path, records):
    with open(path, "w") as fh:
        for r in records:
            fh.write(json.dumps(r) + "\n")
    return path


def _rec(p, size, sha):
    return {"kind": "file", "path": p, "size": size,
            "sha256": sha}


class TestDuplicateClassification(unittest.TestCase):
    def test_detects_duplicate_group(self):
        d = _tmpdir()
        mm = _write_jsonl(d + "/m.jsonl", [
            _rec("/a1", 10, "aa"), _rec("/a2", 10, "aa"),
            _rec("/b", 5, "bb")])
        out = classify_duplicates(mm)
        self.assertEqual(out["duplicate_groups"], 1)
        self.assertEqual(out["duplicate_files"], 2)
        self.assertEqual(out["wasted_bytes"], 10)

    def test_unique_files_no_groups(self):
        d = _tmpdir()
        mm = _write_jsonl(d + "/m.jsonl", [
            _rec("/a", 10, "aa"), _rec("/b", 5, "bb")])
        out = classify_duplicates(mm)
        self.assertEqual(out["duplicate_groups"], 0)

    def test_zero_byte_files_separated(self):
        d = _tmpdir()
        mm = _write_jsonl(d + "/m.jsonl", [
            _rec("/e1", 0, "ee"), _rec("/e2", 0, "ee"),
            _rec("/a", 10, "aa")])
        out = classify_duplicates(mm)
        self.assertEqual(out["empty_files"], 2)
        self.assertEqual(out["duplicate_groups"], 0)

    def test_provenance_preserved(self):
        d = _tmpdir()
        mm = _write_jsonl(d + "/m.jsonl", [
            _rec("/x/first", 7, "cc"),
            _rec("/y/second", 7, "cc")])
        out = classify_duplicates(mm)
        self.assertEqual(out["groups"][0]["paths"],
                         ["/x/first", "/y/second"])

    def test_policy_note_present(self):
        d = _tmpdir()
        mm = _write_jsonl(d + "/m.jsonl", [
            _rec("/a", 3, "aa"), _rec("/b", 3, "aa")])
        out = classify_duplicates(mm)
        self.assertEqual(out["groups"][0]["policy"],
                         "RECORD_DUPLICATION_ONLY")

    def test_path_conflict_reported(self):
        d = _tmpdir()
        mm = _write_jsonl(d + "/m.jsonl", [
            _rec("/a", 3, "aa"), _rec("/a", 3, "bb")])
        out = classify_duplicates(mm)
        self.assertEqual(out["path_conflicts"], ["/a"])

    def test_missing_on_disk_reported(self):
        d = _tmpdir()
        mm = _write_jsonl(d + "/m.jsonl", [
            _rec("/no/such/file", 3, "aa"),
            _rec(__file__, 3, "bb")])
        out = classify_duplicates(mm, check_disk=True)
        self.assertEqual(out["missing_on_disk"],
                         ["/no/such/file"])

    def test_missing_manifest_fails_closed(self):
        with self.assertRaises(DuplicateAuditError) as ctx:
            classify_duplicates("/no/m.jsonl")
        self.assertEqual(ctx.exception.args[0],
                         "MANIFEST_MISSING")

    def test_bad_json_fails_closed(self):
        d = _tmpdir()
        open(d + "/bad.jsonl", "w").write("{oops}\n")
        with self.assertRaises(DuplicateAuditError) as ctx:
            classify_duplicates(d + "/bad.jsonl")
        self.assertEqual(ctx.exception.args[0],
                         "MANIFEST_BAD_JSON:1")

    def test_wasted_bytes_summed_over_groups(self):
        d = _tmpdir()
        mm = _write_jsonl(d + "/m.jsonl", [
            _rec("/a1", 10, "aa"), _rec("/a2", 10, "aa"),
            _rec("/b1", 4, "bb"), _rec("/b2", 4, "bb"),
            _rec("/b3", 4, "bb")])
        out = classify_duplicates(mm)
        self.assertEqual(out["wasted_bytes"],
                         10 + 4 + 4)
    def test_unhashed_entries_counted_not_classified(self):
        d = _tmpdir()
        mm = _write_jsonl(d + "/m.jsonl", [
            {"kind": "dir", "path": "/tree"},
            _rec("/a", 10, "aa"), _rec("/a2", 10, "aa")])
        out = classify_duplicates(mm)
        self.assertEqual(out["unhashed_entries"], 1)
        self.assertEqual(out["files"], 3)
        self.assertEqual(out["duplicate_groups"], 1)
        self.assertEqual(out["duplicate_files"], 2)

    def test_unhashed_dir_on_disk_not_missing(self):
        d = _tmpdir()
        os.makedirs(os.path.join(d, "tree"))
        mm = _write_jsonl(d + "/m.jsonl", [
            {"kind": "dir", "path": d + "/tree"},
            _rec(d + "/gone.txt", 3, "aa")])
        out = classify_duplicates(mm, check_disk=True)
        self.assertEqual(out["dir_entries"], 1)
        self.assertEqual(out["unhashed_entries"], 1)
        self.assertEqual(out["missing_on_disk"],
                         [d + "/gone.txt"])

    def test_unhashed_only_manifest_not_empty(self):
        d = _tmpdir()
        mm = _write_jsonl(d + "/m.jsonl", [
            {"kind": "dir", "path": "/d"}])
        out = classify_duplicates(mm)
        self.assertEqual(out["files"], 1)
        self.assertEqual(out["unhashed_entries"], 1)
        self.assertEqual(out["duplicate_groups"], 0)

    def test_dict_without_path_still_fails_closed(self):
        d = _tmpdir()
        open(d + "/m.jsonl", "w").write('{"size": 3}\n')
        with self.assertRaises(DuplicateAuditError) as ctx:
            classify_duplicates(d + "/m.jsonl")
        self.assertEqual(ctx.exception.args[0],
                         "MANIFEST_ENTRY_BAD:1")


if __name__ == "__main__":
    unittest.main()
