import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from omnia_dev_engine.trust_core_v1.federation_envelope import (
    FEDERATION_ENVELOPE_VERSION,
    KIND_RECEIPT_AND_POLICY_SNAPSHOT,
    FederationImporter,
)
from omnia_dev_engine.trust_core_v1.federation_transport import (
    FEDERATION_TRANSPORT_VERSION,
    FederationTransportError,
    SpoolTransport,
)
from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner
from omnia_dev_engine.trust_core_v1.universal_data_model import (
    canonical_digest,
)


def make_envelope(signer, sender_id):
    env = {
        "version": FEDERATION_ENVELOPE_VERSION,
        "kind": KIND_RECEIPT_AND_POLICY_SNAPSHOT,
        "sender_id": sender_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "receipt_rows": [],
        "policy_rules": [],
        "attestation": {"attested": True},
    }
    unsigned = {k: v for k, v in env.items()
                if k not in ("signature_alg", "signature")}
    alg, sig = signer.sign(canonical_digest(unsigned))
    env["signature_alg"] = alg
    env["signature"] = sig
    return env


def craft_wire(signer, envelope, wire_id, sealed_at):
    unsigned = {"transport_version": FEDERATION_TRANSPORT_VERSION,
                "envelope": envelope, "sealed_at": sealed_at,
                "wire_id": wire_id}
    alg, sig = signer.sign(canonical_digest(unsigned))
    return {**unsigned, "seal_alg": alg, "seal_sig": sig}


def drop_wire(node, wire, name=None):
    wid = name or wire["wire_id"]
    path = os.path.join(node._inbox, wid + ".json")
    with open(path, "w") as f:
        json.dump(wire, f)
    return path


class TestSend(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="omnia91-")
        self.signer = ReceiptSigner(b"p" * 32)
        self.node = SpoolTransport("nodeA", self.signer,
                                   os.path.join(self.tmp, "A"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_send_seals_and_stores_in_outbox(self):
        env = make_envelope(self.signer, "nodeA")
        wid = self.node.send(env)
        path = os.path.join(self.node._outbox, wid + ".json")
        self.assertTrue(os.path.exists(path))
        with open(path) as f:
            wire = json.load(f)
        self.assertEqual(wire["envelope"], env)
        self.assertEqual(wire["transport_version"],
                         FEDERATION_TRANSPORT_VERSION)
        self.assertTrue(wire["seal_sig"])
        self.assertTrue(wire["seal_alg"])

    def test_send_rejects_mismatched_sender(self):
        with self.assertRaises(FederationTransportError) as ctx:
            self.node.send(make_envelope(self.signer, "nodeX"))
        self.assertEqual(str(ctx.exception), "SENDER_ID_MISMATCH")

    def test_send_rejects_non_dict(self):
        with self.assertRaises(FederationTransportError) as ctx:
            self.node.send("nope")
        self.assertEqual(str(ctx.exception), "ENVELOPE_MUST_BE_DICT")


class TestRoundtrip(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="omnia91r-")
        self.signer = ReceiptSigner(b"p" * 32)
        self.a = SpoolTransport("nodeA", self.signer,
                                os.path.join(self.tmp, "A"),
                                trusted_sender_ids={"nodeB"})
        self.b = SpoolTransport("nodeB", self.signer,
                                os.path.join(self.tmp, "B"),
                                trusted_sender_ids={"nodeA"})
        self.importer_b = FederationImporter(self.signer,
                                             peer_db_path=None)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _deliver(self, src_node, dst_node, wire_id):
        shutil.copyfile(
            os.path.join(src_node._outbox, wire_id + ".json"),
            os.path.join(dst_node._inbox, wire_id + ".json"))

    def test_roundtrip_accepted_and_processed(self):
        wid = self.a.send(make_envelope(self.signer, "nodeA"))
        self._deliver(self.a, self.b, wid)
        verdicts = self.b.receive_all(self.importer_b)
        self.assertEqual(verdicts, [{"wire_id": wid,
                                     "status": "ACCEPTED",
                                     "reasons": [],
                                     "receipt_count": 0}])
        self.assertTrue(os.path.exists(os.path.join(
            self.b._processed, wid + ".json")))
        self.assertEqual(os.listdir(self.b._inbox), [])

    def test_receive_requires_importer(self):
        with self.assertRaises(FederationTransportError) as ctx:
            self.b.receive_all(None)
        self.assertEqual(str(ctx.exception), "IMPORTER_REQUIRED")

    def test_receive_empty_inbox_returns_empty(self):
        self.assertEqual(self.b.receive_all(self.importer_b), [])


class TestFailClosed(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="omnia91f-")
        self.signer = ReceiptSigner(b"p" * 32)
        self.b = SpoolTransport("nodeB", self.signer,
                                os.path.join(self.tmp, "B"),
                                trusted_sender_ids={"nodeA"})
        self.importer = FederationImporter(self.signer,
                                           peer_db_path=None)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _one(self, wire, name=None):
        drop_wire(self.b, wire, name)
        return self.b.receive_all(self.importer)[0]

    def test_replay_refused(self):
        env = make_envelope(self.signer, "nodeA")
        wid = "replay0001"
        wire = craft_wire(self.signer, env, wid,
                          datetime.now(timezone.utc).isoformat())
        drop_wire(self.b, wire)
        first = self.b.receive_all(self.importer)[0]
        self.assertEqual(first["status"], "ACCEPTED")
        drop_wire(self.b, wire)
        again = self.b.receive_all(self.importer)[0]
        self.assertEqual(again["status"], "QUARANTINED")
        self.assertEqual(again["reasons"], ["REPLAY_DETECTED"])

    def test_stale_wire_refused(self):
        old = (datetime.now(timezone.utc)
               - timedelta(seconds=10000)).isoformat()
        w = craft_wire(self.signer, make_envelope(self.signer,
                       "nodeA"), "stale0001", old)
        v = self._one(w)
        self.assertEqual(v["reasons"], ["ENVELOPE_STALE"])

    def test_future_dated_wire_refused(self):
        fut = (datetime.now(timezone.utc)
               + timedelta(seconds=3600)).isoformat()
        w = craft_wire(self.signer, make_envelope(self.signer,
                       "nodeA"), "future001", fut)
        v = self._one(w)
        self.assertEqual(v["reasons"], ["SEALED_IN_FUTURE"])

    def test_tampered_wire_refused(self):
        env = make_envelope(self.signer, "nodeA")
        w = craft_wire(self.signer, env, "tamper001",
                       datetime.now(timezone.utc).isoformat())
        w["envelope"] = dict(env, policy_rules=[{"forged": True}])
        v = self._one(w)
        self.assertEqual(v["reasons"], ["SEAL_INVALID"])

    def test_wrong_transport_version_refused(self):
        env = make_envelope(self.signer, "nodeA")
        wid = "verxxxx01"
        unsigned = {"transport_version": "omnia-federation-v0",
                    "envelope": env,
                    "sealed_at": datetime.now(
                        timezone.utc).isoformat(),
                    "wire_id": wid}
        alg, sig = self.signer.sign(canonical_digest(unsigned))
        w = {**unsigned, "seal_alg": alg, "seal_sig": sig}
        v = self._one(w)
        self.assertEqual(v["reasons"],
                         ["UNSUPPORTED_TRANSPORT_VERSION"])

    def test_untrusted_sender_refused(self):
        w = craft_wire(self.signer, make_envelope(self.signer,
                       "nodeX"), "evil00001",
                       datetime.now(timezone.utc).isoformat())
        v = self._one(w)
        self.assertEqual(v["reasons"], ["UNTRUSTED_SENDER"])

    def test_bad_json_quarantined(self):
        with open(os.path.join(self.b._inbox, "badjson01.json"),
                  "w") as f:
            f.write("{not json")
        v = self.b.receive_all(self.importer)[0]
        self.assertEqual(v["status"], "QUARANTINED")
        self.assertEqual(v["reasons"], ["BAD_JSON"])

    def test_importer_rejection_quarantined_with_reasons(self):
        env = make_envelope(self.signer, "nodeA")
        env["version"] = "omnia-federation-v0"
        w = craft_wire(self.signer, env, "badenv001",
                       datetime.now(timezone.utc).isoformat())
        v = self._one(w)
        self.assertEqual(v["status"], "QUARANTINED")
        self.assertIn("UNSUPPORTED_VERSION", v["reasons"])
        meta_path = os.path.join(self.b._quarantine,
                                 "badenv001.meta.json")
        self.assertTrue(os.path.exists(meta_path))
        with open(meta_path) as f:
            meta = json.load(f)
        self.assertIn("UNSUPPORTED_VERSION", meta["reasons"])
        self.assertEqual(meta["node_id"], "nodeB")

    def test_nothing_silently_deleted(self):
        w = craft_wire(self.signer, make_envelope(self.signer,
                       "nodeX"), "evil00002",
                       datetime.now(timezone.utc).isoformat())
        self._one(w)
        with open(os.path.join(self.b._inbox, "junk00001.json"),
                  "w") as f:
            f.write("garbage")
        self.b.receive_all(self.importer)
        q = os.listdir(self.b._quarantine)
        self.assertEqual(len([n for n in q if n.endswith(
            ".meta.json")]), 2)
        self.assertEqual(len([n for n in q if n.endswith(".json")
                              and not n.endswith(".meta.json")]), 2)
        self.assertEqual(os.listdir(self.b._inbox), [])
        self.assertGreaterEqual(self.b.stats()["seen"], 2)


class TestConstructor(unittest.TestCase):
    def test_validation(self):
        signer = ReceiptSigner(b"p" * 32)
        with self.assertRaises(ValueError):
            SpoolTransport("", signer, "/tmp/x91a")
        with self.assertRaises(ValueError):
            SpoolTransport("n", "not-a-signer", "/tmp/x91b")
        with self.assertRaises(ValueError):
            SpoolTransport("n", signer, "  ")
        with self.assertRaises(ValueError):
            SpoolTransport("n", signer, "/tmp/x91c",
                           max_age_seconds=0)
        with self.assertRaises(ValueError):
            SpoolTransport("n", signer, "/tmp/x91d",
                           future_skew_seconds=-1)


if __name__ == "__main__":
    unittest.main()
