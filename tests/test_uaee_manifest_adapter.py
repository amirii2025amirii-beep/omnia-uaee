import json
from pathlib import Path

from omnia_dev_engine.integration.uaee_manifest_adapter import adapt_uaee_manifest


def test_adapter_filters_vault_and_bundle_and_keeps_report(tmp_path: Path):
    repo = tmp_path / "repo"
    (repo / "ingestion").mkdir(parents=True)
    raw_manifest = repo / "ingestion/full_absorption_manifest.jsonl"

    valid_sha = "a" * 64
    lines = [
        {"path": "ingestion/uaee_full_tree/README.md", "sha256": valid_sha, "ok": True},
        {"path": "ingestion/uaee_vault_isolated/secret.json", "sha256": valid_sha, "ok": True},
        {"path": "ingestion/uaee_history/uaee_project.bundle", "sha256": valid_sha, "ok": True},
        {"path": "ingestion/uaee_full_tree/bad_hash.py", "sha256": "short", "ok": True},
    ]
    raw_manifest.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")

    merged = tmp_path / "out/merged.jsonl"
    rejected = tmp_path / "out/rejected.json"
    res = adapt_uaee_manifest(repo, merged, rejected)

    assert res.total_seen == 4
    assert res.accepted_count == 1
    assert res.rejected_count == 3
    assert res.rejection_reasons == {
        "VAULT_ISOLATED": 1,
        "BUNDLE_ARTIFACT": 1,
        "INVALID_SHA256": 1,
    }
    assert merged.exists()
    merged_paths = [json.loads(l)["path"] for l in merged.read_text(encoding="utf-8").splitlines()]
    assert merged_paths == ["ingestion/uaee_full_tree/README.md"]
    assert rejected.exists()
