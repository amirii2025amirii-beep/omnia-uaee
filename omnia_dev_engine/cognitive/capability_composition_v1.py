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
