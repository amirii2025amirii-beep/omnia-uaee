from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path

LAYER_MODULES: dict[str, list[str]] = {
    "1_Cognitive_Intelligence": [
        "universal_data_model.py",
        "phase0_baseline.py",
        "claim_engine.py",
        "evidence_registry.py",
        "temporal_validator.py",
        "contradiction_detector.py",
        "independent_validator.py",
    ],
    "2_Developer_Toolkit": [
        "agent_identity.py",
        "task_registry.py",
        "action_registry.py",
        "source_registry.py",
        "dependency_graph.py",
        "policy_engine.py",
        "authorization_gate.py",
    ],
    "3_Evidence_And_Observability": [
        "provenance_engine.py",
        "evidence_graph.py",
        "receipt_generator.py",
        "long_horizon_integrity.py",
        "observability.py",
        "integration_coordinator.py",
    ],
    "4_Platform_And_Autonomy": [
        "knowledge_graph.py",
        "meta_learning_loop.py",
        "research_swarm.py",
        "mcp_tool_registry.py",
        "personal_org_brain.py",
        "autonomous_benchmarking.py",
        "intelligence_mesh.py",
        "cross_session_continuity.py",
    ],
    "5_External_Intelligence": [],
}

LAYER_TESTS: dict[str, list[str]] = {
    "1_Cognitive_Intelligence": [
        "test_phase0_phase1_model.py",
        "test_phase6_phase7_claims_evidence.py",
        "test_phase12_phase13_temporal_contradiction.py",
        "test_phase20_evaluation_negative.py",
    ],
    "2_Developer_Toolkit": [
        "test_phase2_phase3_registry.py",
        "test_phase4_phase5_registry.py",
        "test_phase10_phase11_dep_validator.py",
        "test_phase14_phase15_policy_auth.py",
        "test_phase24_mcp_registry.py",
    ],
    "3_Evidence_And_Observability": [
        "test_phase8_phase9_provenance_graph.py",
        "test_phase16_phase17_receipt_horizon.py",
        "test_phase18_phase19_obs_integration.py",
        "test_phase28_cross_session_continuity.py",
    ],
    "4_Platform_And_Autonomy": [
        "test_phase21_kg_feedback_foundation.py",
        "test_phase22_meta_learning.py",
        "test_phase23_research_swarm.py",
        "test_phase25_personal_org_brain.py",
        "test_phase26_autonomous_benchmarking.py",
        "test_phase27_intelligence_mesh.py",
    ],
    "5_External_Intelligence": [],
}


def main() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    pkg_dir = repo_root / "omnia_dev_engine" / "trust_core_v1"
    tests_dir = pkg_dir / "tests"
    reports_dir = pkg_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    disk_modules = {
        p.name for p in pkg_dir.glob("*.py") if p.name != "__init__.py"
    }
    disk_tests = {p.name for p in tests_dir.glob("test_*.py")}

    gates_file = reports_dir / "layer5_attestation_gates_checklist.json"
    gates_data: dict[str, object] = {}
    if gates_file.is_file():
        gates_data = json.loads(gates_file.read_text(encoding="utf-8"))

    raw_gates = gates_data.get("gates", []) if isinstance(gates_data, dict) else []
    gate_ids = [
        g.get("gate_id")
        for g in raw_gates
        if isinstance(g, dict) and isinstance(g.get("gate_id"), str)
    ]
    unattested_gates = [
        g.get("gate_id")
        for g in raw_gates
        if isinstance(g, dict) and g.get("status") != "ATTESTED_EXTERNALLY"
    ]

    layers_report: dict[str, dict[str, object]] = {}
    for layer_name, expected_mods in LAYER_MODULES.items():
        present_mods = sorted(m for m in expected_mods if m in disk_modules)
        missing_mods = sorted(m for m in expected_mods if m not in disk_modules)

        expected_test_names = LAYER_TESTS.get(layer_name, [])
        present_tests = sorted(t for t in expected_test_names if t in disk_tests)
        missing_tests = sorted(t for t in expected_test_names if t not in disk_tests)

        if layer_name != "5_External_Intelligence":
            readiness_state = (
                "INTERNAL_MODULES_AND_TESTS_PRESENT_UNVERIFIED"
                if not missing_mods and not missing_tests
                else "INCOMPLETE_ARTIFACTS"
            )
            layers_report[layer_name] = {
                "modules_present": len(present_mods),
                "modules_expected": len(expected_mods),
                "missing_modules": missing_mods,
                "tests_present": len(present_tests),
                "tests_expected": len(expected_test_names),
                "missing_tests": missing_tests,
                "readiness_state": readiness_state,
                "verified": False,
            }
        else:
            layers_report[layer_name] = {
                "modules_present": 0,
                "modules_expected": 0,
                "missing_modules": [],
                "tests_present": 0,
                "tests_expected": 0,
                "missing_tests": [],
                "defined_gate_ids": gate_ids,
                "unattested_gate_count": len(unattested_gates),
                "readiness_state": "AWAITING_INDEPENDENT_EXTERNAL_ATTESTATION",
                "verified": False,
            }

    all_mapped_mods = {m for mods in LAYER_MODULES.values() for m in mods}
    unmapped_disk_modules = sorted(disk_modules - all_mapped_mods)

    all_mapped_tests = {t for ts in LAYER_TESTS.values() for t in ts}
    unmapped_disk_tests = sorted(disk_tests - all_mapped_tests)

    generated_at = datetime.now(timezone.utc).isoformat()
    payload = {
        "project": "OMNIA",
        "scope": "FIVE_LAYER_READINESS_CHECK",
        "generated_at_utc": generated_at,
        "isolated_package": "omnia_dev_engine/trust_core_v1",
        "preservation_mode": "ADDITIVE_ISOLATED_NON_DESTRUCTIVE",
        "total_disk_modules": len(disk_modules),
        "total_disk_tests": len(disk_tests),
        "unmapped_disk_modules": unmapped_disk_modules,
        "unmapped_disk_tests": unmapped_disk_tests,
        "verified": False,
        "epistemic_state": "UNKNOWN_UNLESS_EXTERNALLY_ATTESTED",
        "layers": layers_report,
    }

    out_json = reports_dir / "five_layers_readiness_0_28.json"
    out_md = reports_dir / "five_layers_readiness_0_28.md"

    out_json.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    md_lines = [
        "# گزارش وضعیت و آمادگی معماری ۵ لایه‌ای OMNIA Trust Core v1",
        "",
        f"- **زمان ثبت (UTC):** {generated_at}",
        "- **مسیر ایزوله:** `omnia_dev_engine/trust_core_v1`",
        f"- **تعداد کل ماژول‌های روی دیسک:** {len(disk_modules)}",
        f"- **تعداد کل فایل‌های آزمون روی دیسک:** {len(disk_tests)}",
        "- **وضعیت تأیید (`VERIFIED`):** `False`",
        "- **حالت معرفتی:** `UNKNOWN_UNLESS_EXTERNALLY_ATTESTED`",
        "",
    ]

    for layer_name, info in layers_report.items():
        md_lines.extend(
            [
                f"## {layer_name}",
                f"- **وضعیت آمادگی:** `{info['readiness_state']}`",
                f"- **ماژول‌ها:** {info['modules_present']} از {info['modules_expected']}",
                f"- **فایل‌های آزمون:** {info['tests_present']} از {info['tests_expected']}",
                f"- **verified:** `{info['verified']}`",
                "",
            ]
        )

    out_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    print(
        json.dumps(
            {
                "json_report": out_json.relative_to(repo_root).as_posix(),
                "md_report": out_md.relative_to(repo_root).as_posix(),
                "total_disk_modules": len(disk_modules),
                "total_disk_tests": len(disk_tests),
                "unmapped_disk_modules": unmapped_disk_modules,
                "unmapped_disk_tests": unmapped_disk_tests,
                "layer_states": {
                    k: v["readiness_state"] for k, v in layers_report.items()
                },
                "verified": False,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
