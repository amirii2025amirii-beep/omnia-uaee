# OMNIA queue step 064 (2026-12-31): COGNITIVE STEP — §6 Architecture
# Synthesis substrate. Real composition over the §5 discovery registry:
# bindings are validated against the ACTUAL registry (from the code itself),
# manifests are sha-pinned to the registry revision, probes are side-effect
# free, and every attempt is recorded in a persistent ledger — the
# evaluation substrate for the §7 genesis loop.
import sqlite3
import tempfile
import unittest
from pathlib import Path

from omnia_dev_engine.cognitive.capability_composition_v1 import (
    CapabilityCompositionV1,
    CompositionBinding,
    CompositionError,
    PersistentCompositionLedger,
)
from omnia_dev_engine.cognitive.capability_discovery_v1 import CapabilityDiscoveryV1

REPO_ROOT = Path(__file__).resolve().parents[1]


class CompositionResolveTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.registry = CapabilityDiscoveryV1(REPO_ROOT).discover()
        cls.comp = CapabilityCompositionV1(cls.registry)

    def test_rejects_invalid_registry(self):
        with self.assertRaises(CompositionError):
            CapabilityCompositionV1({"capabilities": []})

    def test_resolve_real_capability(self):
        info = self.comp.resolve(
            "omnia_dev_engine.trust_core_v1.compute_execution_router:ComputeExecutionRouter"
        )
        self.assertTrue(info["is_callable"])
        self.assertTrue(info["callable_with_no_args"])  # orchestrator arg optional

    def test_resolve_dataclass_capability_requires_args(self):
        info = self.comp.resolve(
            "omnia_dev_engine.trust_core_v1.collective_orchestration:ComputeTarget"
        )
        self.assertTrue(info["is_callable"])
        self.assertFalse(info["callable_with_no_args"])  # target_id/backend_kind required

    def test_resolve_unknown_capability_raises(self):
        with self.assertRaises(CompositionError) as ctx:
            self.comp.resolve("no.such.module:NoSuchThing")
        self.assertIn("CAPABILITY_NOT_IN_REGISTRY", str(ctx.exception))

    def test_resolve_missing_object_raises(self):
        # Registry says the object exists, but tamper the module name so getattr fails.
        broken = dict(self.registry)
        broken["capabilities"] = [
            dict(c, module="omnia_dev_engine.cognitive.no_such_module_xyz")
            for c in self.registry["capabilities"]
            if c["qualname"] == "CapabilityDiscoveryV1"
        ] + self.registry["capabilities"]
        comp = CapabilityCompositionV1(broken)
        with self.assertRaises(CompositionError):
            comp.resolve(
                "omnia_dev_engine.cognitive.capability_discovery_v1:CapabilityDiscoveryV1"
            )


class CompositionManifestTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.registry = CapabilityDiscoveryV1(REPO_ROOT).discover()
        cls.comp = CapabilityCompositionV1(cls.registry)

    def _bindings(self):
        return [
            CompositionBinding(
                capability_id=(
                    "omnia_dev_engine.trust_core_v1.collective_orchestration:"
                    "CollectiveIntelligenceSynthesizer"
                ),
                role="synthesizer",
            ),
            CompositionBinding(
                capability_id=(
                    "omnia_dev_engine.trust_core_v1.compute_execution_router:"
                    "ComputeExecutionRouter"
                ),
                role="router",
            ),
        ]

    def test_manifest_structure_pins_registry_revision(self):
        m = self.comp.compose(
            composition_id="c-1", objective="probe pipeline",
            bindings=self._bindings(),
        )
        self.assertEqual(m["composition_id"], "c-1")
        self.assertEqual(m["registry_sha256"], self.registry["registry_sha256"])
        self.assertEqual(
            [s["stage"] for s in m["stages"]], [1, 2]
        )
        self.assertEqual(m["stages"][0]["role"], "synthesizer")
        self.assertEqual(len(m["composition_sha256"]), 64)

    def test_manifest_is_deterministic(self):
        m1 = self.comp.compose(
            composition_id="c-2", objective="o", bindings=self._bindings()
        )
        m2 = self.comp.compose(
            composition_id="c-2", objective="o", bindings=self._bindings()
        )
        self.assertEqual(m1, m2)

    def test_manifest_stages_carry_module_sha(self):
        m = self.comp.compose(
            composition_id="c-3", objective="o", bindings=self._bindings()
        )
        for s in m["stages"]:
            self.assertEqual(len(s["module_sha256"]), 64)
            self.assertIn(s["kind"], ("class", "dataclass", "function"))

    def test_empty_bindings_rejected(self):
        with self.assertRaises(CompositionError):
            self.comp.compose(composition_id="c-4", objective="o", bindings=[])

    def test_duplicate_bindings_rejected(self):
        dup = self._bindings() + [self._bindings()[0]]
        with self.assertRaises(CompositionError):
            self.comp.compose(composition_id="c-5", objective="o", bindings=dup)

    def test_unknown_capability_in_chain_rejected(self):
        bad = self._bindings() + [
            CompositionBinding(capability_id="ghost:Nope", role="x")
        ]
        with self.assertRaises(CompositionError):
            self.comp.compose(composition_id="c-6", objective="o", bindings=bad)


class ProbeTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.registry = CapabilityDiscoveryV1(REPO_ROOT).discover()
        cls.comp = CapabilityCompositionV1(cls.registry)

    def test_probe_classifies_zero_arg_callables(self):
        m = self.comp.compose(
            composition_id="p-1",
            objective="o",
            bindings=[
                CompositionBinding(
                    capability_id=(
                        "omnia_dev_engine.trust_core_v1.compute_execution_router:"
                        "ComputeExecutionRouter"
                    ),
                    role="router",
                ),
                CompositionBinding(
                    capability_id=(
                        "omnia_dev_engine.trust_core_v1.collective_orchestration:"
                        "PersistentCollectiveMemory"
                    ),
                    role="memory",
                ),
            ],
        )
        p = self.comp.probe(m)
        by_id = {s["capability_id"].split(":")[-1]: s for s in p["stages"]}
        self.assertTrue(by_id["ComputeExecutionRouter"]["executable_offline"])
        self.assertFalse(by_id["PersistentCollectiveMemory"]["executable_offline"])
        self.assertIn("requires arguments", by_id["PersistentCollectiveMemory"]["reason"])
        self.assertFalse(p["all_executable_offline"])
        self.assertEqual(len(p["probe_sha256"]), 64)

    def test_probe_deterministic(self):
        m = self.comp.compose(
            composition_id="p-2",
            objective="o",
            bindings=[
                CompositionBinding(
                    capability_id=(
                        "omnia_dev_engine.trust_core_v1.compute_execution_router:"
                        "ComputeExecutionRouter"
                    ),
                    role="router",
                ),
            ],
        )
        self.assertEqual(self.comp.probe(m), self.comp.probe(m))

    def test_probe_rejects_registry_revision_mismatch(self):
        m = self.comp.compose(
            composition_id="p-3", objective="o",
            bindings=[
                CompositionBinding(
                    capability_id=(
                        "omnia_dev_engine.trust_core_v1.compute_execution_router:"
                        "ComputeExecutionRouter"
                    ),
                    role="router",
                ),
            ],
        )
        tampered = dict(m, registry_sha256="0" * 64)
        with self.assertRaises(CompositionError):
            self.comp.probe(tampered)


class CompositionLedgerTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.registry = CapabilityDiscoveryV1(REPO_ROOT).discover()
        cls.comp = CapabilityCompositionV1(cls.registry)

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.ledger = PersistentCompositionLedger(
            Path(self.temp_dir.name) / "ledger.db"
        )

    def tearDown(self):
        self.ledger.close()
        self.temp_dir.cleanup()

    def _manifest_and_probe(self):
        m = self.comp.compose(
            composition_id="ledger-1",
            objective="full flow",
            bindings=[
                CompositionBinding(
                    capability_id=(
                        "omnia_dev_engine.trust_core_v1.compute_execution_router:"
                        "ComputeExecutionRouter"
                    ),
                    role="router",
                ),
            ],
        )
        return m, self.comp.probe(m)

    def test_record_and_list_roundtrip(self):
        m, p = self._manifest_and_probe()
        digest = self.ledger.record(manifest=m, probe=p, note="first attempt")
        self.assertEqual(digest, m["composition_sha256"])
        rows = self.ledger.list_records()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["manifest"]["composition_id"], "ledger-1")
        self.assertEqual(rows[0]["probe"]["all_executable_offline"], True)
        self.assertEqual(rows[0]["note"], "first attempt")

    def test_same_composition_replaces_record(self):
        m, p = self._manifest_and_probe()
        self.ledger.record(manifest=m, probe=p, note="a")
        self.ledger.record(manifest=m, probe=p, note="b")
        rows = self.ledger.list_records()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["note"], "b")

    def test_full_genesis_substrate_flow(self):
        """discover -> compose -> probe -> record: the §7 loop substrate, end to end."""
        fresh_registry = CapabilityDiscoveryV1(REPO_ROOT).discover()
        fresh_comp = CapabilityCompositionV1(fresh_registry)
        m = fresh_comp.compose(
            composition_id="genesis-seed",
            objective="discovery-driven composition",
            bindings=[
                CompositionBinding(
                    capability_id=(
                        "omnia_dev_engine.trust_core_v1.collective_orchestration:"
                        "CollectiveIntelligenceSynthesizer"
                    ),
                    role="synthesizer",
                ),
                CompositionBinding(
                    capability_id=(
                        "omnia_dev_engine.trust_core_v1.compute_execution_router:"
                        "ComputeExecutionRouter"
                    ),
                    role="router",
                ),
            ],
        )
        p = fresh_comp.probe(m)
        self.ledger.record(manifest=m, probe=p, note="genesis seed v1")
        rows = self.ledger.list_records()
        self.assertEqual(len(rows), 1)
        self.assertEqual(
            rows[0]["manifest"]["registry_sha256"], fresh_registry["registry_sha256"]
        )
        self.assertEqual(rows[0]["manifest"]["stages"][0]["role"], "synthesizer")


if __name__ == "__main__":
    unittest.main(verbosity=2)
