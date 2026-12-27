#!/usr/bin/env bash
# 004 (self-contained): fix the repair-loop test harness - pass git identity
# explicitly in the fixture (device had no global git identity -> unborn HEAD
# -> "fatal: invalid reference: HEAD" at the ISOLATE station; the tool itself
# is unchanged, sha 72205269). Old->new checksum guard, fail-closed.
F="tests/test_repair_loop.py"
OLD_SHA="fcaad4306974f42d815d05a55b0b5bf3577f6b873a16278337236d0290b5eed7"
NEW_SHA="ad0f5d95823322d8ad67e33c5ad32b4f48878beb0e98796e617ab25a3a692e62"
CUR=$(sha256sum "$F" 2>/dev/null | cut -d' ' -f1)
if [ "$CUR" = "$NEW_SHA" ]; then echo "004_ALREADY_PRESENT"; exit 0; fi
if [ "$CUR" != "$OLD_SHA" ]; then echo "004_PRE_GATE_FAIL_STOP (cur=$CUR)"; exit 1; fi
cat > "$F.new" <<'T4INNER'
"""Behavioral tests for the Phase 98 repair loop (fail-closed cases).

Each test builds a tiny git repo with a deliberately broken function,
then feeds repair_loop.py a patch and checks the verdict.
"""
import json, os, stat, subprocess, sys, pathlib
import pytest

TOOL = pathlib.Path(__file__).resolve().parents[1] / "tools" / "repair_loop.py"

def sh(cmd, cwd, env=None):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=env)

@pytest.fixture()
def repo(tmp_path):
    r = tmp_path / "repo"; (r / "tools").mkdir(parents=True)
    (r / "tools" / "demo.py").write_text("def add(a, b):\n    return 3\n")
    (r / "tests").mkdir()
    (r / "tests" / "test_demo.py").write_text(
        "from tools.demo import add\n\ndef test_add():\n    assert add(1, 1) == 2\n")
    # identity MUST be passed explicitly: the device may have no global
    # git identity, and an unborn HEAD breaks `git worktree add HEAD`
    e = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
             GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    sh(["git", "init", "-q"], r, e); sh(["git", "add", "-A"], r, e)
    sh(["git", "commit", "-qm", "base"], r, e)
    assert sh(["git", "rev-parse", "--verify", "HEAD"], r, e).returncode == 0, \
        "fixture base commit missing (unborn HEAD)"
    return r

def run_loop(repo, patch_text, env_extra, target="tests/test_demo.py"):
    p = repo / "p.diff"; p.write_text(patch_text)
    rd = repo / "receipts"; rd.mkdir(exist_ok=True)
    env = dict(os.environ, OMNIA_RECEIPT_DIR=str(rd), **env_extra)
    cmd = [sys.executable, str(TOOL), "--patch", str(p),
           "--scope", "tools/demo.py,tests/test_demo.py"]
    if target:
        cmd += ["--target-tests", target]
    proc = sh(cmd, repo, env)
    receipts = sorted(rd.glob("repair_receipt_*.json"))
    data = json.loads(receipts[-1].read_text()) if receipts else {}
    return proc.returncode, data, receipts

GOOD = """diff --git a/tools/demo.py b/tools/demo.py\n--- a/tools/demo.py\n+++ b/tools/demo.py\n@@ -1,2 +1,2 @@\n def add(a, b):\n-    return 3\n+    return a + b\n"""

STILL_BAD = GOOD.replace("+    return a + b", "+    return 4")

OUT_OF_SCOPE = """diff --git a/README.md b/README.md\n--- a/README.md\n+++ b/README.md\n@@ -1 +1 @@\n-x\n+y\n"""

def test_malformed_patch_rejected(repo):
    rc, data, _ = run_loop(repo, "this is not a diff", {})
    assert rc == 2 and data["verdict"] == "REJECTED"
    assert "malformed" in data["reason"]

def test_out_of_scope_touch_rejected(repo):
    rc, data, _ = run_loop(repo, OUT_OF_SCOPE, {})
    assert rc == 2 and data["verdict"] == "REJECTED"
    assert data["reason"] == "out_of_scope" and "README.md" in data["outside"]

def test_target_tests_still_failing_rejected(repo):
    rc, data, _ = run_loop(repo, STILL_BAD, {"TARGET": "1"})
    assert rc == 2 and data["verdict"] == "REJECTED"
    assert data["reason"] == "target_tests_still_failing"

def test_green_patch_proposed_never_merged(repo):
    rc, data, receipts = run_loop(repo, GOOD, {})
    assert rc == 0 and data["verdict"] == "PROPOSED_PENDING_HUMAN_GATE"
    assert data["full_suite_result"] == "green"
    mode = stat.S_IMODE(receipts[-1].stat().st_mode)
    assert mode == 0o600
    # nothing merged: the main checkout still has the broken add()
    assert "return 3" in (repo / "tools" / "demo.py").read_text()
T4INNER
echo "$NEW_SHA  $F.new" | sha256sum -c - >/dev/null 2>&1 || { echo "004_CHECKSUM_FAIL_NO_MV"; rm -f "$F.new"; exit 1; }
mv "$F.new" "$F"
echo "004_APPLIED"
