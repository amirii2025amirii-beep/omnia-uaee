from pathlib import Path

from omnia_dev_engine.integration.uaee_bridge import (
    build_uaee_bridge_report,
    load_uaee_core,
)


def test_uaee_bridge_report_matches_manifest_and_hash():
    repo_root = Path(__file__).resolve().parents[1]
    report = build_uaee_bridge_report(repo_root)

    assert report.core_loaded is True
    assert report.sample_hash_verified is True
    assert report.manifest_records == 7811
    assert report.manifest_ok == 7811
    assert "Evidence" in report.core_symbols
    assert "verify_content_hash" in report.core_symbols


def test_load_uaee_core_missing_raises(tmp_path: Path):
    try:
        load_uaee_core(tmp_path)
    except FileNotFoundError:
        assert True
    else:
        raise AssertionError("Expected FileNotFoundError when uaee_core.py is absent")



def test_record_bridge_provenance_isolated(tmp_path: Path):
    from omnia_dev_engine.integration.uaee_bridge import record_bridge_provenance

    repo_root = Path(__file__).resolve().parents[1]
    links_file = tmp_path / "provenance_links.json"
    out = record_bridge_provenance(
        repo_root=repo_root,
        links_path=links_file,
        discovery_id="UAEE-TEST-PROVENANCE",
    )

    assert out["discovery_id"] == "UAEE-TEST-PROVENANCE"
    assert len(out["linked_sources"]) >= 1
    assert all("vault_isolated" not in src and not src.endswith(".bundle") for src in out["linked_sources"])
    assert links_file.exists()
