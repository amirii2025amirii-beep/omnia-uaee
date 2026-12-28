"""Behavioral tests for the Module Builder (bootstrap step 3, fail-closed).

Each test points the tool (OMNIA_REPO_ROOT) at an isolated fake repo,
so the real repository is never polluted by generated drafts.
"""
import json, os, stat, subprocess, sys, pathlib
import pytest

TOOL = pathlib.Path(__file__).resolve().parents[1] / "tools" / "module_builder.py"

SPEC = {
    "path": "tools/new_mod.py",
    "docstring": "Draft module for the step 3 demo.",
    "functions": [
        {"name": "greet", "args": [{"name": "name", "type": "str"}], "returns": "str"},
        {"name": "add", "args": [{"name": "a", "type": "int"}, {"name": "b", "type": "int"}], "returns": "int"},
    ],
}

@pytest.fixture()
def env(tmp_path):
    repo = tmp_path / "repo"
    (repo / "tools").mkdir(parents=True)
    (repo / "tests").mkdir()
    rd = tmp_path / "receipts"; rd.mkdir()
    return {"repo": repo, "rd": rd}

def run_builder(env, spec_data, scope="tools/new_mod.py"):
    sp = env["repo"] / "spec.json"
    if spec_data is None:
        sp.unlink(missing_ok=True)
    else:
        sp.write_text(spec_data if isinstance(spec_data, str) else json.dumps(spec_data))
    p = subprocess.run(
        [sys.executable, str(TOOL), "--spec", str(sp), "--allowed-scope", scope],
        capture_output=True, text=True,
        env=dict(os.environ, OMNIA_RECEIPT_DIR=str(env["rd"]), OMNIA_REPO_ROOT=str(env["repo"])))
    receipts = sorted(env["rd"].glob("modulebuilder_receipt_*.json"))
    data = json.loads(receipts[-1].read_text()) if receipts else {}
    return p.returncode, data

def test_missing_spec_rejected(env):
    rc, data = run_builder(env, None)
    assert rc == 2 and data["reason"] == "missing_spec"

def test_malformed_spec_rejected(env):
    rc, data = run_builder(env, "{definitely not json")
    assert rc == 2 and data["reason"] == "malformed_spec"

def test_out_of_scope_rejected(env):
    rc, data = run_builder(env, SPEC, scope="tools/other.py")
    assert rc == 2 and data["reason"] == "out_of_scope"

def test_path_escape_rejected(env):
    bad = dict(SPEC, path="../evil.py")
    rc, data = run_builder(env, bad, scope="../evil.py")
    assert rc == 2 and data["reason"] == "path_escape"
    assert not (env["repo"].parent / "evil.py").exists()

def test_draft_written_pending_review(env):
    rc, data = run_builder(env, SPEC)
    assert rc == 0 and data["verdict"] == "DRAFT_PENDING_HUMAN_REVIEW"
    assert data["functions"] == ["greet", "add"]
    mod = env["repo"] / "tools" / "new_mod.py"
    tst = env["repo"] / "tests" / "test_new_mod_draft.py"
    assert mod.is_file() and "NotImplementedError" in mod.read_text()
    assert tst.is_file()
    r = subprocess.run([sys.executable, "-m", "pytest", str(tst), "-q"],
                       capture_output=True, text=True, cwd=str(env["repo"]))
    assert r.returncode == 0, r.stdout + r.stderr
    receipts = sorted(env["rd"].glob("modulebuilder_receipt_*.json"))
    assert stat.S_IMODE(receipts[-1].stat().st_mode) == 0o600

def test_refuses_overwrite(env):
    mod = env["repo"] / "tools" / "new_mod.py"
    mod.write_text("# keep me\n")
    rc, data = run_builder(env, SPEC)
    assert rc == 2 and data["reason"] == "target_exists_refuses_overwrite"
    assert mod.read_text() == "# keep me\n"
