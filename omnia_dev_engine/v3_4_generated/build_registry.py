"""Operational build registry for OMNIA v3.4 (non-VERIFIED by design)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any


def compute_file_sha256(file_path: str | Path) -> str:
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"Artifact file not found: {path}")
    return hashlib.sha256(path.read_bytes()).hexdigest()


@dataclass(frozen=True)
class BuildRecord:
    build_id: str
    module_name: str
    module_path: str
    test_path: str
    compile_status: str
    unit_test_status: str
    module_sha256: str
    test_sha256: str
    timestamp_utc: str = field(
        default_factory=lambda: datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    )
    boundary_check: str = "PASS"
    verified: bool = False

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        # Enforce strict non-VERIFIED lock regardless of caller input.
        data["verified"] = False
        return data


class BuildRegistry:
    """Append-only JSON registry scoped to isolated v3_4 paths."""

    def __init__(self, registry_path: str | Path, allowed_root: str | Path | None = None) -> None:
        self.registry_path = Path(registry_path).resolve()
        self.allowed_root = (
            Path(allowed_root).resolve()
            if allowed_root is not None
            else self.registry_path.parent.resolve()
        )
        self._ensure_within_boundary(self.registry_path)
        self.registry_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.registry_path.exists():
            self._write_payload({"engine": "OMNIA_BUILDER_V3_4", "verified": False, "records": []})

    def _ensure_within_boundary(self, target: Path) -> None:
        resolved = target.resolve()
        if resolved != self.allowed_root and self.allowed_root not in resolved.parents:
            raise PermissionError(f"Path outside allowed boundary: {resolved}")

    def _read_payload(self) -> dict[str, Any]:
        raw = json.loads(self.registry_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or not isinstance(raw.get("records"), list):
            raise ValueError("Invalid registry payload structure")
        return raw

    def _write_payload(self, payload: dict[str, Any]) -> None:
        self._ensure_within_boundary(self.registry_path)
        payload["verified"] = False
        self.registry_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    def append_record(self, record: BuildRecord, verify_hashes: bool = True) -> dict[str, Any]:
        self._ensure_within_boundary(Path(record.module_path))
        self._ensure_within_boundary(Path(record.test_path))

        entry = record.to_dict()
        hash_matches = True

        if verify_hashes:
            actual_mod_hash = compute_file_sha256(record.module_path)
            actual_test_hash = compute_file_sha256(record.test_path)
            hash_matches = (
                actual_mod_hash == record.module_sha256
                and actual_test_hash == record.test_sha256
            )
            entry["actual_module_sha256"] = actual_mod_hash
            entry["actual_test_sha256"] = actual_test_hash

        entry["hash_integrity"] = "PASS" if hash_matches else "FAIL"
        entry["verified"] = False

        payload = self._read_payload()
        payload["records"].append(entry)
        self._write_payload(payload)
        return entry

    def list_records(self, build_id: str | None = None) -> list[dict[str, Any]]:
        records = self._read_payload()["records"]
        if build_id is None:
            return list(records)
        return [r for r in records if r.get("build_id") == build_id]
