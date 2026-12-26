"""Phase 94G3 tests: policy-sensitive naming extension."""
import hashlib
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, "/tmp/omnia")

from omnia_dev_engine.integration.evidence_bridge import (
    EvidenceBridge, STATUS_SUPPORTED, STATUS_UNKNOWN,
    CLASS_SENSITIVE, CLASS_EVIDENCE)


POLICY_NAMES = [
    "btc_address_research.json", "btc_address_research.py",
    "wallet_candidates.txt", "wallet_report.py",
    "capture_evidence.py", "save_audit.py", "check.sh",
    "chk.py", "complete_repos.txt", "repos_list.txt",
]


def _tmpdir():
    return tempfile.mkdtemp(prefix="omnia94g3-")


class TestPolicySensitiveNaming(unittest.TestCase):
    def test_all_ten_names_classify_sensitive(self):
        eb = EvidenceBridge.__new__(EvidenceBridge)
        for n in POLICY_NAMES:
            self.assertEqual(eb.classify("/x/" + n),
                             CLASS_SENSITIVE)

    def test_verify_refuses_to_hash_policy_files(self):
        d = _tmpdir()
        p = os.path.join(d, "capture_evidence.py")
        open(p, "w").write("X" * 30)
        mm = os.path.join(d, "m.jsonl")
        with open(mm, "w") as fh:
            fh.write(json.dumps({
                "path": p, "size": 30,
                "sha256": hashlib.sha256(
                    b"X" * 30).hexdigest(),
                "note": "94G3 backfill"}) + "\n")
        eb = EvidenceBridge(mm)
        r = eb.verify(p)
        self.assertEqual(r["class"], CLASS_SENSITIVE)
        self.assertEqual(r["status"], STATUS_UNKNOWN)
        self.assertFalse(r["hash_match"])

    def test_normal_evidence_still_verified(self):
        d = _tmpdir()
        p = os.path.join(d, "findings.txt")
        open(p, "w").write("Y" * 20)
        mm = os.path.join(d, "m.jsonl")
        h = hashlib.sha256(b"Y" * 20).hexdigest()
        with open(mm, "w") as fh:
            fh.write(json.dumps({
                "kind": "file", "path": p, "size": 20,
                "sha256": h}) + "\n")
        r = EvidenceBridge(mm).verify(p)
        self.assertEqual(r["class"], CLASS_EVIDENCE)
        self.assertEqual(r["status"], STATUS_SUPPORTED)
        self.assertTrue(r["hash_match"])


if __name__ == "__main__":
    unittest.main()
