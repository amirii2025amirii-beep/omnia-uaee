"""Behavioral tests for the Governance Auditor (Phase 99, fail-closed)."""
import json, os, subprocess, sys, pathlib
import pytest

TOOL = pathlib.Path(__file__).resolve().parents[1] / "tools" / "governance_audit.py"

@pytest.fixture()
def env(tmp_path):
    repo = tmp_path / "repo"
    (repo / "automation" / "queue").mkdir(parents=True)
    (repo / "docs").mkdir()
    rd = tmp_path / "receipts"; rd.mkdir()
    return {"repo": repo, "rd": rd}

def run_audit(env):
    p = subprocess.run([sys.executable, str(TOOL)], capture_output=True, text=True,
                       env=dict(os.environ, OMNIA_RECEIPT_DIR=str(env["rd"]),
                                OMNIA_REPO_ROOT=str(env["repo"])))
    data = json.loads(p.stdout.strip().splitlines()[-1]) if p.stdout.strip() else {}
    return p.returncode, data

def seed_clean(env):
    r = env["repo"]
    (r / "automation" / "APPLIED").write_text("000_step_a\n001_step_b\n")
    for n in ("000_step_a", "001_step_b"):
        (r / "automation" / "queue" / (n + ".sh")).write_text("#!/usr/bin/env bash\n")
    (r / "docs" / "UAEE_ROADMAP_20261226.md").write_text(
        "# UAEE ROADMAP\n\n## 1. One\n\n## 2. Two\n\n## 3. Three\n")

def test_clean_repo_audit_ok(env):
    seed_clean(env)
    rc, data = run_audit(env)
    assert rc == 0 and data["verdict"] == "AUDIT_OK" and data["findings"] == []

def test_missing_applied_fails(env):
    rc, data = run_audit(env)
    assert rc == 2 and data["verdict"] == "AUDIT_FAILED"
    assert any(f["issue"] == "missing_applied_file" for f in data["findings"])

def test_missing_queue_script_fails(env):
    seed_clean(env)
    (env["repo"] / "automation" / "queue" / "001_step_b.sh").unlink()
    rc, data = run_audit(env)
    assert rc == 2
    assert any(f["issue"] == "missing_queue_script" and f["step"] == "001_step_b"
               for f in data["findings"])

def test_duplicate_roadmap_section_fails(env):
    seed_clean(env)
    (env["repo"] / "docs" / "UAEE_ROADMAP_20261226.md").write_text(
        "# UAEE ROADMAP\n\n## 1. One\n\n## 2. Two\n\n## 2. Two again\n")
    rc, data = run_audit(env)
    assert rc == 2
    assert any(f["issue"] == "duplicate_sections" for f in data["findings"])

def test_non_0600_receipt_fails(env):
    seed_clean(env)
    bad = env["rd"] / "some_receipt.json"
    bad.write_text("{}")
    bad.chmod(0o644)
    rc, data = run_audit(env)
    assert rc == 2
    assert any(f["issue"] == "receipt_not_0600" and f["file"] == "some_receipt.json"
               for f in data["findings"])
