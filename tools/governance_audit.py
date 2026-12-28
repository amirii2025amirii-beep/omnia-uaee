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
