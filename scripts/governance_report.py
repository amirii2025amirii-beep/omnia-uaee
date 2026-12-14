#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime


def build_report(db_path: str, policy_path: str | None, limit: int) -> dict:
    rt = GovernedRuntime(db_path=db_path, policy_path=policy_path)
    try:
        audit = rt.audit()
        try:
            receipts = rt.receipts()
        except ValueError:
            receipts = []
        rules = [
            {
                "rule_id": r.rule_id,
                "action_type": r.action_type,
                "risk_level": r.risk_level,
                "verdict": r.verdict,
                "requires_human_approval": r.requires_human_approval,
            }
            for r in sorted(rt.policy_engine._rules.values(), key=lambda x: x.rule_id)
        ]
        return {
            "db_path": str(db_path),
            "audit": audit,
            "receipt_count": len(receipts),
            "status_counts": dict(Counter(r.status for r in receipts)),
            "recent_receipts": [
                {
                    "execution_id": r.execution_id,
                    "status": r.status,
                    "executor_kind": r.executor_kind,
                    "requested_at": r.requested_at,
                    "receipt_hash": r.receipt_hash[:12],
                    "error_note": r.error_note,
                }
                for r in receipts[-limit:]
            ],
            "policy_rules": rules,
        }
    finally:
        rt.close()


def main() -> int:
    ap = argparse.ArgumentParser(description="OMNIA governance ledger report")
    ap.add_argument("--db", required=True, help="path to ledger sqlite file")
    ap.add_argument("--policy", default=None, help="path to policy json file")
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    args = ap.parse_args()

    report = build_report(args.db, args.policy, args.limit)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        audit = report["audit"]
        print(f"Ledger: {report['db_path']}")
        print(f"Receipts: {report['receipt_count']} | by status: {report['status_counts']}")
        print(
            f"Chain valid: {audit['chain_valid']} | "
            f"Signatures valid: {audit['signatures_valid']} | "
            f"Readable: {audit['ledger_readable']}"
        )
        print(f"Policy rules: {len(report['policy_rules'])}")
        for rule in report["policy_rules"]:
            approval = " (human approval)" if rule["requires_human_approval"] else ""
            print(f"  - {rule['rule_id']}: {rule['action_type']} @ {rule['risk_level']} -> {rule['verdict']}{approval}")
        print("Recent receipts:")
        for rec in report["recent_receipts"]:
            line = f"  [{rec['status']}] {rec['execution_id']} ({rec['executor_kind']}) {rec['requested_at']} hash={rec['receipt_hash']}"
            if rec["error_note"]:
                line += f" note={rec['error_note']}"
            print(line)

    audit = report["audit"]
    return 0 if (audit["chain_valid"] and audit["signatures_valid"] and audit["ledger_readable"]) else 1


if __name__ == "__main__":
    sys.exit(main())
