from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from omnia_dev_engine.v3_4_generated.build_registry import (
    BuildRecord,
    BuildRegistry,
    compute_file_sha256,
)
from omnia_dev_engine.v3_4_generated.build_reporter import generate_build_summary


class V34RegistryReporterTests(unittest.TestCase):
    def _create_sample_artifacts(self, base: Path) -> tuple[Path, Path, str, str]:
        mod_file = base / "sample_mod.py"
        test_file = base / "test_sample_mod.py"
        mod_file.write_text("VALUE = 1\n", encoding="utf-8")
        test_file.write_text("import unittest\n", encoding="utf-8")
        return (
            mod_file,
            test_file,
            hashlib.sha256(mod_file.read_bytes()).hexdigest(),
            hashlib.sha256(test_file.read_bytes()).hexdigest(),
        )

    def test_append_verify_hash_and_keep_verified_false(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            mod_file, test_file, mod_hash, test_hash = self._create_sample_artifacts(tmp_path)
            reg_path = tmp_path / "registry.json"

            registry = BuildRegistry(registry_path=reg_path, allowed_root=tmp_path)
            rec = BuildRecord(
                build_id="B_20261209T180000Z",
                module_name="sample_mod",
                module_path=str(mod_file),
                test_path=str(test_file),
                compile_status="PASS",
                unit_test_status="PASS",
                module_sha256=mod_hash,
                test_sha256=test_hash,
                verified=True,  # Attempted override must be forced to False
            )
            stored = registry.append_record(rec, verify_hashes=True)

            self.assertEqual(stored["hash_integrity"], "PASS")
            self.assertFalse(stored["verified"])
            self.assertFalse(json.loads(reg_path.read_text(encoding="utf-8"))["verified"])
            self.assertEqual(compute_file_sha256(mod_file), mod_hash)

    def test_hash_mismatch_flagged_without_verifying(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            mod_file, test_file, _, test_hash = self._create_sample_artifacts(tmp_path)
            reg_path = tmp_path / "registry.json"

            registry = BuildRegistry(registry_path=reg_path, allowed_root=tmp_path)
            rec = BuildRecord(
                build_id="B_MISMATCH",
                module_name="sample_mod",
                module_path=str(mod_file),
                test_path=str(test_file),
                compile_status="PASS",
                unit_test_status="PASS",
                module_sha256="0" * 64,
                test_sha256=test_hash,
            )
            stored = registry.append_record(rec, verify_hashes=True)
            self.assertEqual(stored["hash_integrity"], "FAIL")
            self.assertFalse(stored["verified"])

    def test_boundary_violation_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            allowed_dir = tmp_path / "allowed"
            outside_dir = tmp_path / "outside"
            allowed_dir.mkdir()
            outside_dir.mkdir()

            outside_mod = outside_dir / "outside.py"
            outside_test = allowed_dir / "test_outside.py"
            outside_mod.write_text("X = 1\n", encoding="utf-8")
            outside_test.write_text("Y = 1\n", encoding="utf-8")

            registry = BuildRegistry(
                registry_path=allowed_dir / "registry.json",
                allowed_root=allowed_dir,
            )
            rec = BuildRecord(
                build_id="B_BOUNDARY",
                module_name="outside",
                module_path=str(outside_mod),
                test_path=str(outside_test),
                compile_status="PASS",
                unit_test_status="PASS",
                module_sha256=compute_file_sha256(outside_mod),
                test_sha256=compute_file_sha256(outside_test),
            )
            with self.assertRaises(PermissionError):
                registry.append_record(rec, verify_hashes=True)

    def test_summary_generation_and_report_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            mod_file, test_file, mod_hash, test_hash = self._create_sample_artifacts(tmp_path)
            registry = BuildRegistry(registry_path=tmp_path / "registry.json", allowed_root=tmp_path)

            build_id = "B_SUMMARY_01"
            registry.append_record(
                BuildRecord(
                    build_id=build_id,
                    module_name="sample_mod",
                    module_path=str(mod_file),
                    test_path=str(test_file),
                    compile_status="PASS",
                    unit_test_status="PASS",
                    module_sha256=mod_hash,
                    test_sha256=test_hash,
                )
            )

            report_file = tmp_path / "summary.json"
            summary = generate_build_summary(
                records=registry.list_records(build_id=build_id),
                build_id=build_id,
                report_output_path=report_file,
            )

            self.assertEqual(summary["total_records"], 1)
            self.assertEqual(summary["hash_integrity_ratio"], "1/1")
            self.assertEqual(summary["issues_count"], 0)
            self.assertFalse(summary["implementation_complete"])
            self.assertFalse(summary["verified"])
            self.assertTrue(report_file.is_file())


if __name__ == "__main__":
    unittest.main()
