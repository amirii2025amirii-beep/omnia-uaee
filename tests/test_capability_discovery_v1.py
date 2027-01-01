# OMNIA queue step 063 (2026-12-31): COGNITIVE STEP — §5 Cognitive Discovery.
# Real discovery, not a hand-written list: the registry is built by AST-
# parsing the runtime trees; tests prove it finds REAL known capabilities
# of this repo and stays deterministic and fail-soft.
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from omnia_dev_engine.cognitive.capability_discovery_v1 import (
    CapabilityDiscoveryV1,
    DiscoveredCapability,
    SCAN_PACKAGES,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


class CapabilityDiscoveryTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.disc = CapabilityDiscoveryV1(REPO_ROOT)
        cls.registry = cls.disc.discover()

    def test_registry_is_deterministic(self):
        again = self.disc.discover()
        self.assertEqual(self.registry, again)
        self.assertEqual(
            self.registry["registry_sha256"], again["registry_sha256"]
        )

    def test_scans_expected_packages_and_finds_modules(self):
        self.assertEqual(
            self.registry["packages_scanned"], list(SCAN_PACKAGES)
        )
        self.assertGreater(self.registry["modules_scanned"], 100)

    def test_discovers_real_known_capabilities(self):
        ids = {c["capability_id"] for c in self.registry["capabilities"]}
        for expected in (
            "omnia_dev_engine.trust_core_v1.compute_execution_router:ComputeExecutionRouter",
            "omnia_dev_engine.trust_core_v1.execution_envelope_store:PersistentExecutionEnvelopeStore",
            "omnia_dev_engine.trust_core_v1.collective_orchestration:CollectiveIntelligenceSynthesizer",
        ):
            self.assertIn(expected, ids)

    def test_dataclass_kind_is_detected_from_code(self):
        caps = {
            c["capability_id"]: c["kind"] for c in self.registry["capabilities"]
        }
        self.assertEqual(
            caps["omnia_dev_engine.trust_core_v1.collective_orchestration:ComputeTarget"],
            "dataclass",
        )
        self.assertEqual(
            caps["omnia_dev_engine.trust_core_v1.compute_execution_router:ExecutionEnvelope"],
            "dataclass",
        )

    def test_private_names_are_excluded(self):
        for c in self.registry["capabilities"]:
            self.assertFalse(c["qualname"].startswith("_"))

    def test_module_sha256_matches_file_content(self):
        rec = next(
            m for m in self.registry["module_records"]
            if m["module"].endswith("collective_orchestration")
        )
        real = hashlib.sha256(
            (REPO_ROOT / rec["file"]).read_bytes()
        ).hexdigest()
        self.assertEqual(rec["module_sha256"], real)
        cap = next(
            c for c in self.registry["capabilities"]
            if c["module"] == rec["module"] and c["qualname"] == "ComputeTarget"
        )
        self.assertEqual(cap["module_sha256"], real)

    def test_docstrings_are_extracted(self):
        cap = next(
            c for c in self.registry["capabilities"]
            if c["qualname"] == "ComputeExecutionRouter"
        )
        self.assertIn("envelopes", cap["docstring"])

    def test_dependencies_recorded(self):
        rec = next(
            m for m in self.registry["module_records"]
            if m["module"].endswith("compute_execution_router")
        )
        self.assertTrue(
            any("collective_orchestration" in d for d in rec["dependencies"])
        )

    def test_query_filters(self):
        dataclasses = self.disc.query(self.registry, kind="dataclass")
        self.assertTrue(dataclasses)
        self.assertTrue(all(c["kind"] == "dataclass" for c in dataclasses))
        trust_only = self.disc.query(
            self.registry, module_prefix="omnia_dev_engine.trust_core_v1"
        )
        self.assertGreater(len(trust_only), 10)
        by_name = self.disc.query(self.registry, name_contains="Synthesizer")
        self.assertEqual(
            {c["qualname"] for c in by_name}, {"CollectiveIntelligenceSynthesizer"}
        )
        empty = self.disc.query(self.registry, kind="no-such-kind")
        self.assertEqual(empty, [])

    def test_to_json_roundtrip(self):
        payload = json.loads(self.disc.to_json(self.registry))
        self.assertEqual(
            payload["registry_sha256"], self.registry["registry_sha256"]
        )

    def test_discovered_capability_is_frozen(self):
        cap = DiscoveredCapability(
            capability_id="x:y", module="x", qualname="y",
            kind="function", docstring="", module_sha256="0" * 64,
        )
        with self.assertRaises(Exception):
            cap.qualname = "z"

    def test_fail_soft_on_broken_module_in_temp_package(self):
        """A syntax-broken file must be recorded as an error, not crash discovery."""
        with tempfile.TemporaryDirectory() as td:
            pkg = Path(td) / "omnia_dev_engine" / "broken_pkg"
            pkg.mkdir(parents=True)
            (pkg / "__init__.py").write_text("")
            (pkg / "ok_mod.py").write_text(
                "def visible_capability():\n    return 1\n"
            )
            (pkg / "bad_mod.py").write_text("def broken(:\n")
            disc = CapabilityDiscoveryV1(
                td, packages=("omnia_dev_engine/broken_pkg",)
            )
            reg = disc.discover()
            self.assertEqual(reg["modules_scanned"], 3)  # __init__ + ok_mod + bad_mod
            bad = next(
                m for m in reg["module_records"]
                if m["module"].endswith("bad_mod")
            )
            self.assertEqual(len(bad["errors"]), 1)
            self.assertTrue(bad["errors"][0].startswith("SYNTAX:"))
            ok_caps = [c["qualname"] for c in reg["capabilities"]]
            self.assertEqual(ok_caps, ["visible_capability"])

    def test_registry_sha_changes_when_source_changes(self):
        with tempfile.TemporaryDirectory() as td:
            pkg = Path(td) / "pkg"
            pkg.mkdir()
            f = pkg / "mod.py"
            f.write_text("def cap_a():\n    return 1\n")
            reg1 = CapabilityDiscoveryV1(td, packages=("pkg",)).discover()
            f.write_text("def cap_a():\n    return 2\n")
            reg2 = CapabilityDiscoveryV1(td, packages=("pkg",)).discover()
            self.assertNotEqual(
                reg1["registry_sha256"], reg2["registry_sha256"]
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
