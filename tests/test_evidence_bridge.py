"""Phase 94F tests: UAEE evidence bridge + trust gate."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, "/tmp/omnia")

from omnia_dev_engine.integration.evidence_bridge import (
    CLASS_EVIDENCE, CLASS_SENSITIVE, CLASS_THIRD_PARTY,
    EvidenceBridge, EvidenceBridgeError,
    STATUS_SUPPORTED, STATUS_UNKNOWN, evaluate_authorization)


def _tmpdir():
    return tempfile.mkdtemp(prefix="omnia94f-")


def _make_manifest(d, entries, name="manifest.jsonl"):
    p = os.path.join(d, name)
    with open(p, "w") as fh:
        for e in entries:
            fh.write(json.dumps(e) + "\n")
    return p


class TestEvidenceBridge(unittest.TestCase):
    def test_load_and_register_unknown(self):
        d = _tmpdir()
        ev = os.path.join(d, "evidence.txt")
        open(ev, "w").write("hello evidence")
        import hashlib
        h = hashlib.sha256(open(ev, "rb").read()).hexdigest()
        m = _make_manifest(d, [{"kind": "file", "path": ev,
                                "size": 14, "sha256": h}])
        eb = EvidenceBridge(m)
        rec = eb.register(ev)
        self.assertEqual(rec["status"], STATUS_UNKNOWN)
        self.assertEqual(rec["class"], CLASS_EVIDENCE)

    def test_missing_manifest_fails_closed(self):
        with self.assertRaises(EvidenceBridgeError) as ctx:
            EvidenceBridge("/nonexistent/manifest.jsonl")
        self.assertEqual(ctx.exception.args[0], "MANIFEST_MISSING")

    def test_bad_json_fails_closed(self):
        d = _tmpdir()
        p = os.path.join(d, "bad.jsonl")
        open(p, "w").write("{not json}\n")
        with self.assertRaises(EvidenceBridgeError) as ctx:
            EvidenceBridge(p)
        self.assertTrue(ctx.exception.args[0].startswith(
            "MANIFEST_BAD_JSON"))

    def test_self_reference_excluded(self):
        d = _tmpdir()
        m = _make_manifest(d, [
            {"kind": "file", "path": d + "/uaee_inventory/m.jsonl",
             "size": 1, "sha256": "00"},
            {"kind": "file", "path": d + "/real.txt",
             "size": 2, "sha256": "11"},
        ])
        eb = EvidenceBridge(m)
        self.assertFalse(eb.has(d + "/uaee_inventory/m.jsonl"))
        self.assertTrue(eb.has(d + "/real.txt"))

    def test_path_not_in_manifest_fails_closed(self):
        d = _tmpdir()
        m = _make_manifest(d, [{"kind": "file", "path": "/a",
                                "size": 1, "sha256": "00"}])
        eb = EvidenceBridge(m)
        with self.assertRaises(EvidenceBridgeError) as ctx:
            eb.register("/not/in/manifest")
        self.assertEqual(ctx.exception.args[0], "PATH_NOT_IN_MANIFEST")

    def test_verify_hash_match_upgrades_to_supported(self):
        d = _tmpdir()
        ev = os.path.join(d, "claims.json")
        open(ev, "w").write('{"claim": "A061"}')
        import hashlib
        h = hashlib.sha256(open(ev, "rb").read()).hexdigest()
        m = _make_manifest(d, [{"kind": "file", "path": ev,
                                "size": 16, "sha256": h}])
        rec = EvidenceBridge(m).verify(ev)
        self.assertTrue(rec["hash_match"])
        self.assertEqual(rec["status"], STATUS_SUPPORTED)

    def test_verify_corrupted_file_stays_unknown(self):
        d = _tmpdir()
        ev = os.path.join(d, "claims.json")
        open(ev, "w").write("original")
        m = _make_manifest(d, [{"kind": "file", "path": ev,
                                "size": 8, "sha256": "ff" * 32}])
        open(ev, "w").write("tampered")
        rec = EvidenceBridge(m).verify(ev)
        self.assertFalse(rec["hash_match"])
        self.assertEqual(rec["status"], STATUS_UNKNOWN)

    def test_verify_missing_file_fails_closed(self):
        d = _tmpdir()
        m = _make_manifest(d, [{"kind": "file", "path": "/gone/x",
                                "size": 1, "sha256": "00"}])
        rec = EvidenceBridge(m).verify("/gone/x")
        self.assertFalse(rec["hash_match"])
        self.assertEqual(rec["status"], STATUS_UNKNOWN)

    def test_classify_sensitive(self):
        d = _tmpdir()
        m = _make_manifest(d, [{"kind": "file",
                                "path": d + "/uaee_btc_a01.py",
                                "size": 1, "sha256": "00"}])
        eb = EvidenceBridge(m)
        self.assertEqual(eb.classify(d + "/uaee_btc_a01.py"),
                         CLASS_SENSITIVE)
        ev = os.path.join(d, "uaee_btc_a01.py")
        open(ev, "w").write("x")
        rec = eb.verify(ev)
        self.assertEqual(rec["class"], CLASS_SENSITIVE)
        self.assertEqual(rec["status"], STATUS_UNKNOWN)
        self.assertFalse(rec["hash_match"])

    def test_classify_third_party(self):
        eb = EvidenceBridge(_make_manifest(_tmpdir(), [
            {"kind": "file", "path": "/x/y", "size": 1,
             "sha256": "00"}]))
        self.assertEqual(
            eb.classify("/home/u/uaee-wallet-research/repos/BlueWallet"),
            CLASS_THIRD_PARTY)


class TestTrustGate(unittest.TestCase):
    def test_unknown_evidence_denied(self):
        r = evaluate_authorization(STATUS_UNKNOWN, True, True)
        self.assertEqual(r["decision"], "DENY")
        self.assertEqual(r["reason"], "EVIDENCE_NOT_SUPPORTED")

    def test_policy_refused(self):
        r = evaluate_authorization(STATUS_SUPPORTED, False, True)
        self.assertEqual(r["reason"], "POLICY_REFUSES")

    def test_human_approval_missing(self):
        r = evaluate_authorization(STATUS_SUPPORTED, True, False)
        self.assertEqual(r["reason"], "HUMAN_APPROVAL_MISSING")

    def test_all_gates_pass(self):
        r = evaluate_authorization(STATUS_SUPPORTED, True, True)
        self.assertEqual(r["decision"], "ALLOW")


if __name__ == "__main__":
    unittest.main()
