"""Behavioral tests for the Design Drafter (bootstrap step 4, fail-closed).

Each test points the tool (OMNIA_REPO_ROOT) at an isolated fake repo,
so the real repository is never polluted by generated drafts.
"""
import json, os, stat, subprocess, sys, pathlib
import pytest

TOOL = pathlib.Path(__file__).resolve().parents[1] / "tools" / "design_drafter.py"

OUTLINE = {
    "path": "docs/DEMO_DESIGN_DRAFT.md",
    "title": "Demo design (step 4 draft)",
    "sections": [
        {"heading": "Goal", "bullets": ["Provide a demo target.", "Stay fail-closed."]},
        {"heading": "Checks", "bullets": ["Full suite before master."]},
    ],
}

@pytest.fixture()
def env(tmp_path):
    repo = tmp_path / "repo"
    (repo / "docs").mkdir(parents=True)
    rd = tmp_path / "receipts"; rd.mkdir()
    return {"repo": repo, "rd": rd}

def run_drafter(env, outline_data, scope="docs/DEMO_DESIGN_DRAFT.md"):
    op = env["repo"] / "outline.json"
    if outline_data is None:
        op.unlink(missing_ok=True)
    else:
        op.write_text(outline_data if isinstance(outline_data, str) else json.dumps(outline_data))
    p = subprocess.run(
        [sys.executable, str(TOOL), "--outline", str(op), "--allowed-scope", scope],
        capture_output=True, text=True,
        env=dict(os.environ, OMNIA_RECEIPT_DIR=str(env["rd"]), OMNIA_REPO_ROOT=str(env["repo"])))
    receipts = sorted(env["rd"].glob("designdrafter_receipt_*.json"))
    data = json.loads(receipts[-1].read_text()) if receipts else {}
    return p.returncode, data

def test_missing_outline_rejected(env):
    rc, data = run_drafter(env, None)
    assert rc == 2 and data["reason"] == "missing_outline"

def test_malformed_outline_rejected(env):
    rc, data = run_drafter(env, "{not json at all")
    assert rc == 2 and data["reason"] == "malformed_outline"

def test_out_of_scope_rejected(env):
    rc, data = run_drafter(env, OUTLINE, scope="docs/OTHER.md")
    assert rc == 2 and data["reason"] == "out_of_scope"

def test_path_escape_rejected(env):
    bad = dict(OUTLINE, path="../evil.md")
    rc, data = run_drafter(env, bad, scope="../evil.md")
    assert rc == 2 and data["reason"] == "path_escape"
    assert not (env["repo"].parent / "evil.md").exists()

def test_outside_docs_rejected(env):
    bad = dict(OUTLINE, path="tools/notes.md")
    rc, data = run_drafter(env, bad, scope="tools/notes.md")
    assert rc == 2 and data["reason"] == "target_not_under_docs"
    assert not (env["repo"] / "tools" / "notes.md").exists()

def test_draft_written_pending_review(env):
    rc, data = run_drafter(env, OUTLINE)
    assert rc == 0 and data["verdict"] == "DRAFT_PENDING_HUMAN_REVIEW"
    assert data["sections"] == 2
    doc = env["repo"] / "docs" / "DEMO_DESIGN_DRAFT.md"
    text = doc.read_text()
    assert doc.is_file() and "DRAFT_PENDING_HUMAN_REVIEW" in text
    assert "## 1. Goal" in text and "## 2. Checks" in text
    receipts = sorted(env["rd"].glob("designdrafter_receipt_*.json"))
    assert stat.S_IMODE(receipts[-1].stat().st_mode) == 0o600

def test_refuses_overwrite(env):
    doc = env["repo"] / "docs" / "DEMO_DESIGN_DRAFT.md"
    doc.write_text("# keep me\n")
    rc, data = run_drafter(env, OUTLINE)
    assert rc == 2 and data["reason"] == "target_exists_refuses_overwrite"
    assert doc.read_text() == "# keep me\n"
