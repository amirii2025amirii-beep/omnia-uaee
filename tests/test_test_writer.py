"""Behavioral tests for the Test-Writer (bootstrap step 2, fail-closed)."""
import json, os, stat, subprocess, sys, pathlib
import pytest

TOOL = pathlib.Path(__file__).resolve().parents[1] / "tools" / "test_writer.py"

MODULE_SRC = '''import hashlib


def stable_id(text):
    """Demo target (Phase 98): deterministic short id."""
    return "omnia-" + hashlib.sha256(text.encode()).hexdigest()[:12]
'''

@pytest.fixture()
def env(tmp_path):
    # test_writer resolves REPO relative to its own file; we run the REAL
    # tool against the REAL repo files, using an isolated receipt dir.
    rd = tmp_path / "receipts"; rd.mkdir()
    return {"rd": rd, "repo": TOOL.parents[1]}

def run_tool(env, module, scope):
    p = subprocess.run(
        [sys.executable, str(TOOL), "--module", module, "--allowed-scope", scope],
        capture_output=True, text=True, env=dict(os.environ, OMNIA_RECEIPT_DIR=str(env["rd"])))
    receipts = sorted(env["rd"].glob("testwriter_receipt_*.json"))
    data = json.loads(receipts[-1].read_text()) if receipts else {}
    return p.returncode, data

def test_missing_module_rejected(env):
    rc, data = run_tool(env, "tools/no_such_module.py", "tools/demo_repair_target.py")
    assert rc == 2 and data["reason"] == "missing_module"

def test_out_of_scope_rejected(env):
    rc, data = run_tool(env, "tools/test_writer.py", "tools/demo_repair_target.py")
    assert rc == 2 and data["reason"] == "out_of_scope"

def test_draft_written_pending_review(env):
    draft = TOOL.parents[1] / "tests" / "test_demo_repair_target_draft.py"
    if draft.exists():
        draft.unlink()
    try:
        rc, data = run_tool(env, "tools/demo_repair_target.py", "tools/demo_repair_target.py")
        assert rc == 0 and data["verdict"] == "DRAFT_PENDING_HUMAN_REVIEW"
        assert data["functions"] == ["stable_id"]
        assert "snapshot" in draft.read_text()
        receipts = sorted(env["rd"].glob("testwriter_receipt_*.json"))
        assert stat.S_IMODE(receipts[-1].stat().st_mode) == 0o600
    finally:
        draft.unlink(missing_ok=True)

def test_refuses_overwrite(env):
    draft = TOOL.parents[1] / "tests" / "test_demo_repair_target_draft.py"
    try:
        draft.write_text("# keep me\n")
        rc, data = run_tool(env, "tools/demo_repair_target.py", "tools/demo_repair_target.py")
        assert rc == 2 and data["reason"] == "draft_exists_refuses_overwrite"
        assert draft.read_text() == "# keep me\n"
    finally:
        draft.unlink(missing_ok=True)
