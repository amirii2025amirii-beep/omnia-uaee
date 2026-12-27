#!/usr/bin/env bash
# 003 (self-contained): Phase 98 implementation - tools/repair_loop.py +
# tests/test_repair_loop.py. Constants embedded (lesson 94N-fix).
# Checksum-guarded, fail-closed, idempotent.
PY_SHA="722052690c497ce0d73c0c87b0cfd1904893acc25c0442ad77ec1248461d7959"
T_SHA="fcaad4306974f42d815d05a55b0b5bf3577f6b873a16278337236d0290b5eed7"
mkdir -p tools tests
if [ ! -f tools/repair_loop.py ]; then
cat > tools/repair_loop.py.new <<'PYINNER'
#!/usr/bin/env python3
"""OMNIA Repair Agent loop (Phase 98, step 1 - assisted scenario).

Implements: DETECT -> ISOLATE -> PROPOSE -> TEST -> RECEIPT -> HUMAN GATE.
Fail-closed at every station. This tool NEVER merges: the best verdict
it can produce is PROPOSED_PENDING_HUMAN_GATE; only the maintainer
merges, inside the recorded worktree.

Exit codes: 0 = proposed (pending human gate), 2 = rejected, 1 = error.
"""
import argparse, json, os, re, subprocess, sys, tempfile, time

def run(cmd, cwd, env=None):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=env)
    return p.returncode, ((p.stdout or "") + (p.stderr or ""))[-4000:]

def patch_paths(text):
    paths = set()
    for m in re.finditer(r"^diff --git a/(\S+) b/(\S+)$", text, re.M):
        paths.add(m.group(1)); paths.add(m.group(2))
    return sorted(paths)

def receipt_dir():
    d = os.environ.get("OMNIA_RECEIPT_DIR") or os.path.expanduser("~/uaee_inventory")
    os.makedirs(d, exist_ok=True)
    return d

def write_receipt(payload):
    d = receipt_dir()
    path = os.path.join(d, "repair_receipt_%s.json" % time.strftime("%Y%m%d-%H%M%S"))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=1, sort_keys=True)
    os.chmod(path, 0o600)
    return path

def main(argv=None):
    ap = argparse.ArgumentParser(description="OMNIA repair loop (fail-closed, never merges)")
    ap.add_argument("--patch", required=True, help="unified diff file")
    ap.add_argument("--scope", required=True, help="comma-separated allowed paths")
    ap.add_argument("--target-tests", default="", help="space-separated failing tests to fix")
    args = ap.parse_args(argv)
    base = {"tool": "repair_loop", "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}
    with open(args.patch, "r", encoding="utf-8", errors="replace") as f:
        text = f.read()
    base["patch_sha256"] = __import__("hashlib").sha256(text.encode()).hexdigest()
    scope = {s.strip() for s in args.scope.split(",") if s.strip()}
    touched = patch_paths(text)
    base["touched"] = touched
    if not touched:
        base.update(verdict="REJECTED", reason="malformed_patch_no_diff_headers")
        print(json.dumps(base)); write_receipt(base); return 2
    outside = [p for p in touched if p not in scope]
    if outside:
        base.update(verdict="REJECTED", reason="out_of_scope", outside=outside)
        print(json.dumps(base)); write_receipt(base); return 2
    wt = tempfile.mkdtemp(prefix="omnia-repair-")
    rc, out = run(["git", "worktree", "add", "-f", wt, "HEAD"], os.getcwd())
    if rc != 0:
        base.update(verdict="REJECTED", reason="worktree_failed", detail=out)
        print(json.dumps(base)); write_receipt(base); return 2
    base["worktree"] = wt
    rc, out = run(["git", "apply", "--check", os.path.abspath(args.patch)], wt)
    if rc != 0:
        base.update(verdict="REJECTED", reason="malformed_patch_apply_check_failed", detail=out)
        print(json.dumps(base)); write_receipt(base); return 2
    rc, out = run(["git", "apply", os.path.abspath(args.patch)], wt)
    if rc != 0:
        base.update(verdict="REJECTED", reason="apply_failed", detail=out)
        print(json.dumps(base)); write_receipt(base); return 2
    env = dict(os.environ)
    targets = args.target_tests.split()
    if targets:
        rc, out = run([sys.executable, "-m", "pytest", "-q"] + targets, wt, env)
        base["target_tests_result"] = "green" if rc == 0 else "red"
        if rc != 0:
            base.update(verdict="REJECTED", reason="target_tests_still_failing", detail=out)
            print(json.dumps(base)); write_receipt(base); return 2
    rc, out = run([sys.executable, "-m", "pytest", "-q"], wt, env)
    base["full_suite_result"] = "green" if rc == 0 else "red"
    base["full_suite_tail"] = out[-800:]
    if rc != 0:
        base.update(verdict="REJECTED", reason="full_suite_not_green")
        print(json.dumps(base)); write_receipt(base); return 2
    base.update(verdict="PROPOSED_PENDING_HUMAN_GATE",
                merge_hint="review wt, then commit+merge manually; this tool never merges")
    print(json.dumps(base))
    write_receipt(base)
    return 0

if __name__ == "__main__":
    sys.exit(main())
PYINNER
echo "$PY_SHA  tools/repair_loop.py.new" | sha256sum -c - >/dev/null 2>&1 || { echo "003_PY_CHECKSUM_FAIL_NO_MV"; rm -f tools/repair_loop.py.new; exit 1; }
mv tools/repair_loop.py.new tools/repair_loop.py
echo "003_PY_OK"
else
echo "003_PY_ALREADY_PRESENT"
fi
if [ ! -f tests/test_repair_loop.py ]; then
cat > tests/test_repair_loop.py.new <<'TINNER'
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
    e = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
             GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    sh(["git", "init", "-q"], r); sh(["git", "add", "-A"], r)
    sh(["git", "commit", "-qm", "base"], r)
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
TINNER
echo "$T_SHA  tests/test_repair_loop.py.new" | sha256sum -c - >/dev/null 2>&1 || { echo "003_T_CHECKSUM_FAIL_NO_MV"; rm -f tests/test_repair_loop.py.new; exit 1; }
mv tests/test_repair_loop.py.new tests/test_repair_loop.py
echo "003_T_OK"
else
echo "003_T_ALREADY_PRESENT"
fi
echo "003_APPLIED"
