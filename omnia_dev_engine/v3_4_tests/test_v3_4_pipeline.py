from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from omnia_dev_engine.v3_4_generated.pipeline_runner import (
    load_manifest_and_run,
    run_v3_4_pipeline,
)


class V34PipelineTests(unittest.TestCase):
    def test_end_to_end_pipeline_order_and_non_verified_lock(self) -> None:
        spec = {
            "system": "OMNIA",
            "version": "3.4",
            "custom_meta": "keep_me",
            "modules": [
                {
                    "name": "planner_mod",
                    "purpose": "Resolve build order after parser_mod",
                    "dependencies": ["parser_mod"],
                },
                {
                    "name": "parser_mod",
                    "purpose": "Parse architecture manifest safely",
                    "dependencies": [],
                },
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ws = root / "ws_v3_4"
            result = run_v3_4_pipeline(
                architecture_spec=spec,
                workspace_root=ws,
                allowed_root=root,
                build_id="B_PIPELINE_01",
            )

            self.assertEqual(result["build_order"], ["parser_mod", "planner_mod"])
            self.assertFalse(result["verified"])
            self.assertFalse(result["implementation_complete"])
            self.assertFalse(result["summary"]["verified"])
            self.assertEqual(result["summary"]["hash_integrity_ratio"], "2/2")
            self.assertTrue(Path(result["report_path"]).is_file())
            self.assertTrue(Path(result["registry_path"]).is_file())

            report_data = json.loads(Path(result["report_path"]).read_text(encoding="utf-8"))
            self.assertFalse(report_data["verified"])

    def test_load_manifest_and_run_with_sample_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = root / "arch.json"
            manifest.write_text(
                json.dumps(
                    {
                        "modules": [
                            {
                                "name": "mod_b",
                                "purpose": "Dependent module B",
                                "dependencies": ["mod_a"],
                            },
                            {
                                "name": "mod_a",
                                "purpose": "Base module A",
                                "dependencies": [],
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )
            ws = root / "isolated_run"
            out = load_manifest_and_run(
                manifest_path=manifest,
                workspace_root=ws,
                allowed_root=root,
                build_id="B_MANIFEST_01",
            )
            self.assertEqual(out["build_order"], ["mod_a", "mod_b"])
            self.assertFalse(out["verified"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
