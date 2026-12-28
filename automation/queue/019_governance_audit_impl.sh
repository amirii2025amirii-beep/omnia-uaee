#!/usr/bin/env bash
# 019 (self-contained): Phase 99 - Governance Auditor (the system
# audits itself): APPLIED<->queue consistency, ROADMAP section
# integrity (append-only discipline), receipt 0600 hygiene.
# Checksum-guarded, fail-closed, idempotent. Constants embedded
# (94N-fix). OMNIA_REPO_ROOT override isolates tests.
M="tools/governance_audit.py"
T="tests/test_governance_audit.py"
M_SHA="8951bb72f745c6feb1288c7a447641fb2ed5f396abdb7a5d32cd8fb1f0cab556"
T_SHA="9f0b64239ee816304e8bf20f05409ef3149fdf6c0ffa0fd3ed1eece02530b357"
if [ -f "$M" ] && [ -f "$T" ]; then echo "019_ALREADY_PRESENT"; exit 0; fi
mkdir -p tools tests
cat > "$M.new" <<'G19INNER_MOD'
#!/usr/bin/env python3
"""OMNIA Governance Auditor (Phase 99 - the system audits itself).

Checks the repository's own governance invariants:

1. automation/APPLIED <-> automation/queue consistency: every applied
   step must have its queue script on disk.
2. ROADMAP section integrity: "## N." numbers strictly increasing and
   unique (append-only discipline).
3. Receipt hygiene: every file in the receipt directory
   (OMNIA_RECEIPT_DIR or ~/uaee_inventory) must be mode 0600.

Verdict AUDIT_OK (exit 0) or AUDIT_FAILED (exit 2); every run writes
a 0600 receipt (governance_audit_receipt_*). Repo root defaults to
this tool's repo and can be overridden with OMNIA_REPO_ROOT (tests).

Exit codes: 0 = audit ok, 2 = audit failed, 1 = error.
"""
import argparse, json, os, re, stat, sys, time
from pathlib import Path

REPO = Path(os.environ.get("OMNIA_REPO_ROOT") or Path(__file__).resolve().parents[1])
SEC_RE = re.compile(r"^## (\d+)\. ")

def receipt_dir():
    d = os.environ.get("OMNIA_RECEIPT_DIR") or os.path.expanduser("~/uaee_inventory")
    return Path(d)

def write_receipt(payload):
    d = receipt_dir(); d.mkdir(parents=True, exist_ok=True)
    path = d / ("governance_audit_receipt_%s.json" % time.strftime("%Y%m%d-%H%M%S"))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=1, sort_keys=True)
    os.chmod(path, 0o600)
    return str(path)

def finish(base, verdict, findings):
    base.update(verdict=verdict, findings=findings)
    print(json.dumps(base))
    write_receipt(base)
    return 0 if verdict == "AUDIT_OK" else 2

def audit():
    findings = []
    applied_path = REPO / "automation" / "APPLIED"
    queue_dir = REPO / "automation" / "queue"
    if not applied_path.is_file():
        findings.append({"check": "applied_consistency", "issue": "missing_applied_file"})
    else:
        applied = [l.strip() for l in applied_path.read_text(encoding="utf-8").splitlines() if l.strip()]
        for entry in applied:
            if not (queue_dir / (entry + ".sh")).is_file():
                findings.append({"check": "applied_consistency", "issue": "missing_queue_script", "step": entry})
    road = REPO / "docs" / "UAEE_ROADMAP_20261226.md"
    if road.is_file():
        nums = []
        for line in road.read_text(encoding="utf-8").splitlines():
            m = SEC_RE.match(line)
            if m:
                nums.append(int(m.group(1)))
        if nums != sorted(nums):
            findings.append({"check": "roadmap_sections", "issue": "sections_not_increasing", "sections": nums})
        if len(nums) != len(set(nums)):
            findings.append({"check": "roadmap_sections", "issue": "duplicate_sections", "sections": nums})
    rd = receipt_dir()
    if rd.is_dir():
        for f in sorted(rd.iterdir()):
            if f.is_file() and stat.S_IMODE(f.stat().st_mode) != 0o600:
                findings.append({"check": "receipt_permissions", "issue": "receipt_not_0600",
                                 "file": f.name, "mode": oct(stat.S_IMODE(f.stat().st_mode))})
    return findings

def main(argv=None):
    ap = argparse.ArgumentParser(description="OMNIA Governance Auditor (read-only)")
    args = ap.parse_args(argv)
    base = {"tool": "governance_audit", "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "repo": str(REPO)}
    findings = audit()
    return finish(base, "AUDIT_OK" if not findings else "AUDIT_FAILED", findings)

if __name__ == "__main__":
    sys.exit(main())
G19INNER_MOD
cat > "$T.new" <<'G19INNER_TST'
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
G19INNER_TST
echo "$M_SHA  $M.new" | sha256sum -c - >/dev/null 2>&1 || { echo "019_CHECKSUM_FAIL_NO_MV"; rm -f "$M.new" "$T.new"; exit 1; }
echo "$T_SHA  $T.new" | sha256sum -c - >/dev/null 2>&1 || { echo "019_CHECKSUM_FAIL_NO_MV"; rm -f "$M.new" "$T.new"; exit 1; }
mv "$M.new" "$M"
mv "$T.new" "$T"
python3 -m py_compile "$M" || { echo "019_PY_COMPILE_FAIL"; exit 1; }
echo "019_APPLIED"
