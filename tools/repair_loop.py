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
