"""Phase 94J tests: provenance linkage (audit condition 4)."""
import hashlib
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, "/tmp/omnia")

from omnia_dev_engine.integration.evidence_bridge import (
    EvidenceBridge)
from omnia_dev_engine.integration.provenance import (
    ProvenanceError, ProvenanceLedger)


def _tmpdir():
    return tempfile.mkdtemp(prefix="omnia94j-")


def _mkfile(d, name, content):
    p = os.path.join(d, name)
    open(p, "w").write(content)
    return p


def _sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def _bridge(d, entries):
    mm = os.path.join(d, "m.jsonl")
    with open(mm, "w") as fh:
        for e in entries:
            fh.write(json.dumps(e) + "\n")
    return EvidenceBridge(mm)


class TestProvenanceLedger(unittest.TestCase):
    def _setup(self, d):
        src = _mkfile(d, "source.txt", "S" * 40)
        disc = _mkfile(d, "discovery.txt", "D" * 10)
        bridge = _bridge(d, [{"kind": "file", "path": src,
                              "size": 40,
                              "sha256": _sha(src)}])
        return bridge, src, disc

    def test_link_records_provenance(self):
        d = _tmpdir()
        bridge, src, disc = self._setup(d)
        led = ProvenanceLedger(bridge)
        rec = led.link("D001", disc, [src], note="x")
        self.assertEqual(rec["discovery_id"], "D001")
        self.assertEqual(rec["discovery_sha256"],
                         _sha(disc))
        self.assertEqual(rec["sources"][0]["path"], src)

    def test_duplicate_id_fails_closed(self):
        d = _tmpdir()
        bridge, src, disc = self._setup(d)
        led = ProvenanceLedger(bridge)
        led.link("D001", disc, [src])
        with self.assertRaises(ProvenanceError) as ctx:
            led.link("D001", disc, [src])
        self.assertEqual(ctx.exception.args[0],
                         "PROVENANCE_DUPLICATE_ID")

    def test_missing_discovery_fails_closed(self):
        d = _tmpdir()
        bridge, src, _ = self._setup(d)
        led = ProvenanceLedger(bridge)
        with self.assertRaises(ProvenanceError) as ctx:
            led.link("D001", d + "/nope.txt", [src])
        self.assertEqual(ctx.exception.args[0],
                         "PROVENANCE_DISCOVERY_MISSING")

    def test_source_not_in_manifest_fails_closed(self):
        d = _tmpdir()
        bridge, src, disc = self._setup(d)
        led = ProvenanceLedger(bridge)
        with self.assertRaises(ProvenanceError) as ctx:
            led.link("D001", disc, [d + "/ghost.txt"])
        self.assertEqual(ctx.exception.args[0],
                         "PROVENANCE_SOURCE_NOT_IN_MANIFEST")

    def test_empty_sources_fails_closed(self):
        d = _tmpdir()
        bridge, src, disc = self._setup(d)
        led = ProvenanceLedger(bridge)
        with self.assertRaises(ProvenanceError) as ctx:
            led.link("D001", disc, [])
        self.assertEqual(ctx.exception.args[0],
                         "PROVENANCE_SOURCE_EMPTY")

    def test_evaluate_supported(self):
        d = _tmpdir()
        bridge, src, disc = self._setup(d)
        led = ProvenanceLedger(bridge)
        led.link("D001", disc, [src])
        out = led.evaluate("D001")
        self.assertEqual(out["status"], "SUPPORTED")
        self.assertEqual(out["sources"][0]["status"],
                         "SUPPORTED")

    def test_evaluate_detects_discovery_change(self):
        d = _tmpdir()
        bridge, src, disc = self._setup(d)
        led = ProvenanceLedger(bridge)
        led.link("D001", disc, [src])
        open(disc, "w").write("CHANGED")
        out = led.evaluate("D001")
        self.assertEqual(out["status"],
                         "DISCOVERY_CHANGED")

    def test_evaluate_detects_source_change(self):
        d = _tmpdir()
        bridge, src, disc = self._setup(d)
        led = ProvenanceLedger(bridge)
        led.link("D001", disc, [src])
        open(src, "w").write("TAMPERED")
        out = led.evaluate("D001")
        self.assertEqual(out["status"], "UNKNOWN")
        self.assertEqual(out["reason"],
                         "PROVENANCE_SOURCES_UNVERIFIED")

    def test_sensitive_source_stays_unknown(self):
        d = _tmpdir()
        sens = _mkfile(d, "capture_evidence.py", "Z" * 5)
        disc = _mkfile(d, "discovery.txt", "D" * 10)
        bridge = _bridge(d, [{"kind": "file", "path": sens,
                              "size": 5,
                              "sha256": _sha(sens)}])
        led = ProvenanceLedger(bridge)
        led.link("D001", disc, [sens])
        out = led.evaluate("D001")
        self.assertEqual(out["status"], "UNKNOWN")

    def test_ledger_persists_append_only(self):
        d = _tmpdir()
        bridge, src, disc = self._setup(d)
        lp = os.path.join(d, "links.jsonl")
        led = ProvenanceLedger(bridge, links_path=lp)
        led.link("D001", disc, [src])
        led2 = ProvenanceLedger(bridge, links_path=lp)
        self.assertIsNotNone(led2.record("D001"))
        with self.assertRaises(ProvenanceError) as ctx:
            led2.link("D001", disc, [src])
        self.assertEqual(ctx.exception.args[0],
                         "PROVENANCE_DUPLICATE_ID")


if __name__ == "__main__":
    unittest.main()
