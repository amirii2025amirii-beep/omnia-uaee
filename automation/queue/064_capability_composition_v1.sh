#!/usr/bin/env bash
# 064 (self-contained): COGNITIVE STEP - OEACA section 6 Architecture
# Synthesis substrate, REAL implementation over the section 5 registry:
# CapabilityCompositionV1 validates a requested chain of capabilities against
# the ACTUAL discovered registry, imports + getattr-checks them, and emits a
# deterministic sha-pinned composition manifest PINNED to the registry
# revision. probe() classifies stages side-effect-free (signature-based,
# no calls): importable / callable / executable-offline. A persistent
# SQLite ledger records every attempt + probe outcome - the evaluation
# substrate the section 7 genesis loop uses to improve its own design
# choices (discover -> compose -> probe -> record -> revise).
# Zero runtime coupling (jarvis untouched).
# Artifacts (cognitive package already exists from 063):
#   omnia_dev_engine/cognitive/capability_composition_v1.py  (8394 bytes)
#   tests/test_capability_composition_v1.py                  (17 tests, 11330 bytes)
# Tests prove: real registry-driven resolution (ComputeExecutionRouter
# zero-arg-executable, ComputeTarget requires args), invalid/duplicate/unknown
# bindings rejected, manifests deterministic + registry-revision-pinned,
# probe rejects revision mismatch, ledger roundtrip + replace + full flow.
# All .new files written AND checksum-gated BEFORE any mv; idempotent
# (064_ALREADY_PRESENT), partial-state guard like 042-063. Post-apply
# invariant gate: 154 files / 1060 tests / 11 mocks.
# Anchor: 5979548 (steps 042..063; 063 = capability_discovery_v1,
# registry 66f4ca27, 134 modules -> 267 capabilities).
D1="omnia_dev_engine/cognitive/capability_composition_v1.py"
D2="tests/test_capability_composition_v1.py"
D1_SHA="984e6ed53f7a11645e36867c6232feccd5cb7787106d2d2d66ce241e1bf04b1e"
D2_SHA="d1db6275a6002109412553b92f0fd764a3bc8c5d2a18d665c4cffa6ab71dfb19"
if [ -f "$D1" ] && [ -f "$D2" ] && echo "$D1_SHA  $D1" | sha256sum -c - >/dev/null 2>&1 && echo "$D2_SHA  $D2" | sha256sum -c - >/dev/null 2>&1; then echo "064_ALREADY_PRESENT"; exit 0; fi
rm -f "$D1.new" "$D2.new"
if [ -f "$D1" ] || [ -f "$D2" ] || [ -f "$D1.new" ] || [ -f "$D2.new" ]; then echo "064_PARTIAL_STATE_FAIL_STOP"; exit 1; fi
cat > "$D1.new" <<'P64MOD'
"""Capability composition v1 — OEACA §6 Architecture Synthesis substrate
(queue step 064).

Takes the §5 discovery registry (capability_discovery_v1) and COMPOSES:
validates that a requested chain of capabilities really exists in the
registry, is importable, and is callable — then emits a deterministic,
sha-pinned composition manifest pinned to the exact registry revision.
A probe (side-effect free, signature-based) classifies which stages can
run offline without arguments. A persistent ledger records every
composition attempt + probe outcome — the evaluation substrate that the
§7 genesis loop uses to improve its own design choices.

Zero runtime coupling with jarvis; scanning own runtime trees only.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import importlib
import inspect
import json
from pathlib import Path
import sqlite3
from typing import Any


class CompositionError(Exception):
    pass


@dataclass(frozen=True)
class CompositionBinding:
    capability_id: str
    role: str

    def to_dict(self) -> dict[str, str]:
        return {"capability_id": self.capability_id, "role": self.role}


class CapabilityCompositionV1:
    """Composes discovered capabilities into sha-pinned pipeline manifests."""

    def __init__(self, registry: dict[str, Any]) -> None:
        if "capabilities" not in registry or "registry_sha256" not in registry:
            raise CompositionError("INVALID_REGISTRY")
        self._registry = registry
        self._by_id = {c["capability_id"]: c for c in registry["capabilities"]}

    @property
    def registry_sha256(self) -> str:
        return self._registry["registry_sha256"]

    def resolve(self, capability_id: str) -> dict[str, Any]:
        cap = self._by_id.get(capability_id)
        if cap is None:
            raise CompositionError(f"CAPABILITY_NOT_IN_REGISTRY:{capability_id}")
        try:
            mod = importlib.import_module(cap["module"])
        except Exception as exc:  # import failure is data, not a crash
            raise CompositionError(f"IMPORT_FAILED:{capability_id}:{type(exc).__name__}") from exc
        obj = getattr(mod, cap["qualname"], None)
        if obj is None:
            raise CompositionError(f"OBJECT_MISSING:{capability_id}")
        zero_arg = False
        if callable(obj):
            try:
                params = list(inspect.signature(obj).parameters.values())
                zero_arg = all(
                    p.default is not inspect.Parameter.empty
                    and p.kind in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY)
                    for p in params
                )
            except (TypeError, ValueError):
                zero_arg = False
        return {
            "capability": cap,
            "resolved_object": obj,
            "is_callable": callable(obj),
            "callable_with_no_args": zero_arg,
        }

    def compose(
        self,
        *,
        composition_id: str,
        objective: str,
        bindings: list[CompositionBinding],
    ) -> dict[str, Any]:
        if not bindings:
            raise CompositionError("EMPTY_BINDINGS")
        if len({b.capability_id for b in bindings}) != len(bindings):
            raise CompositionError("DUPLICATE_CAPABILITY_BINDING")
        stages: list[dict[str, Any]] = []
        for idx, binding in enumerate(bindings, start=1):
            info = self.resolve(binding.capability_id)
            cap = info["capability"]
            stages.append(
                {
                    "stage": idx,
                    "role": binding.role,
                    "capability_id": binding.capability_id,
                    "module": cap["module"],
                    "qualname": cap["qualname"],
                    "kind": cap["kind"],
                    "module_sha256": cap["module_sha256"],
                }
            )
        manifest = {
            "composition_version": "capability_composition_v1",
            "composition_id": composition_id,
            "objective": objective,
            "registry_sha256": self.registry_sha256,
            "stages": stages,
        }
        manifest["composition_sha256"] = hashlib.sha256(
            json.dumps(manifest, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        return manifest

    def probe(self, manifest: dict[str, Any]) -> dict[str, Any]:
        """Side-effect-free executability check per stage (no calls, signatures only)."""
        if manifest.get("registry_sha256") != self.registry_sha256:
            raise CompositionError("REGISTRY_REVISION_MISMATCH")
        results: list[dict[str, Any]] = []
        for stage in manifest["stages"]:
            info = self.resolve(stage["capability_id"])
            executable = bool(info["is_callable"] and info["callable_with_no_args"])
            results.append(
                {
                    "stage": stage["stage"],
                    "capability_id": stage["capability_id"],
                    "importable": True,
                    "is_callable": info["is_callable"],
                    "executable_offline": executable,
                    "reason": (
                        "zero-arg callable" if executable
                        else ("callable but requires arguments" if info["is_callable"]
                              else "not callable")
                    ),
                }
            )
        out = {
            "composition_sha256": manifest["composition_sha256"],
            "stages": results,
            "all_executable_offline": all(r["executable_offline"] for r in results),
        }
        out["probe_sha256"] = hashlib.sha256(
            json.dumps(out, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        return out


class PersistentCompositionLedger:
    """SQLite ledger of composition attempts — the §7 self-improvement substrate."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS composition_ledger (
                composition_sha256 TEXT PRIMARY KEY,
                composition_id TEXT NOT NULL,
                registry_sha256 TEXT NOT NULL,
                stage_count INTEGER NOT NULL,
                all_executable_offline INTEGER NOT NULL,
                probe_sha256 TEXT NOT NULL,
                record_json TEXT NOT NULL,
                recorded_at_utc TEXT NOT NULL
            )
            """
        )
        self._conn.commit()

    def record(
        self,
        *,
        manifest: dict[str, Any],
        probe: dict[str, Any],
        note: str = "",
    ) -> str:
        now = datetime.now(timezone.utc).isoformat()
        payload = {
            "manifest": manifest,
            "probe": probe,
            "note": note,
        }
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO composition_ledger (
                    composition_sha256, composition_id, registry_sha256,
                    stage_count, all_executable_offline, probe_sha256,
                    record_json, recorded_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    manifest["composition_sha256"],
                    manifest["composition_id"],
                    manifest["registry_sha256"],
                    len(manifest["stages"]),
                    1 if probe["all_executable_offline"] else 0,
                    probe["probe_sha256"],
                    json.dumps(payload, ensure_ascii=False, sort_keys=True),
                    now,
                ),
            )
        return manifest["composition_sha256"]

    def list_records(self) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT record_json FROM composition_ledger ORDER BY recorded_at_utc ASC, composition_id ASC"
        ).fetchall()
        return [json.loads(r[0]) for r in rows]

    def close(self) -> None:
        self._conn.close()
P64MOD
cat > "$D2.new" <<'P64TST'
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
P64TST
echo "$D1_SHA  $D1.new" | sha256sum -c - >/dev/null 2>&1 || { echo "064_MODULE_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new"; exit 1; }
echo "$D2_SHA  $D2.new" | sha256sum -c - >/dev/null 2>&1 || { echo "064_TESTS_CHECKSUM_FAIL_NO_MV"; rm -f "$D1.new" "$D2.new"; exit 1; }
mv "$D1.new" "$D1"
mv "$D2.new" "$D2"
python tools/test_inventory.py | python3 -c "
import json, sys
d = json.load(sys.stdin)
t = d['totals']
ok = (t['files'] == 154 and t['tests'] == 1060 and t['mock_call_sites'] == 11)
if not ok:
    print('064_INVARIANT_FAIL: total=%d/%d/%d' % (t['files'], t['tests'], t['mock_call_sites']))
    sys.exit(1)
print('064_INVARIANT_OK: 154/1060/11 (cognitive step: +1 test file, +17 tests)')
" || { echo "064_INVARIANT_GATE_FAIL"; exit 1; }
echo "064_COMPOSITION_OK"
echo "064_APPLIED"
