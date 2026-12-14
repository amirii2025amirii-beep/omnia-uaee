from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path

FIVE_LAYER_MAP: dict[str, list[str]] = {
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

LAYER_DESCRIPTIONS: dict[str, str] = {
    "1_Cognitive_Intelligence": "مدیریت ادعاها، شواهد، اعتبارسنجی زمانی، کشف تناقض و اعتبارسنجی مستقل بدون اتکا به اجماع مدل‌ها.",
    "2_Developer_Toolkit": "ثبت هویت عامل‌ها، وظایف، کنش‌ها و منابع، گراف وابستگی، سیاست‌ها و دروازه‌های مجوز با پیش‌فرض رد (Default-Deny).",
    "3_Evidence_And_Observability": "زنجیره و گراف تبارشناسی، رسیدهای قابل بازتولید، پایش انحراف در افق بلند، مشاهده‌پذیری و هماهنگی یکپارچه.",
    "4_Platform_And_Autonomy": "گراف دانش، حلقه فرایادگیری، خوشه پژوهش، رجیستری ابزار MCP، مغز سازمانی/شخصی، بنچمارکینگ خودکار، مش هوش و تداوم بین‌جلسه‌ای.",
    "5_External_Intelligence": "لایه راستی‌آزمایی و گواهی‌دهی مستقل خارجی؛ بدون اتستیشن خارجی، وضعیت همه مؤلفه‌ها UNKNOWN و verified=False باقی می‌ماند.",
}


def main() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    pkg_dir = repo_root / "omnia_dev_engine" / "trust_core_v1"
    reports_dir = pkg_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    actual_modules = sorted(
        p.name
        for p in pkg_dir.glob("*.py")
        if p.name != "__init__.py"
    )

    mapped_names = [m for mods in FIVE_LAYER_MAP.values() for m in mods]
    unmapped_modules = sorted(set(actual_modules) - set(mapped_names))
    missing_from_disk = sorted(set(mapped_names) - set(actual_modules))

    layers_detail: dict[str, dict[str, object]] = {}
    for layer_name, mod_list in FIVE_LAYER_MAP.items():
        present = [m for m in mod_list if m in actual_modules]
        layers_detail[layer_name] = {
            "description": LAYER_DESCRIPTIONS[layer_name],
            "module_count": len(present),
            "modules": present,
        }

    if unmapped_modules:
        layers_detail["Unmapped_Modules"] = {
            "description": "ماژول‌های کشف‌شده روی دیسک که هنوز در نگاشت لایه‌ها دسته‌بندی نشده‌اند.",
            "module_count": len(unmapped_modules),
            "modules": unmapped_modules,
        }

    payload = {
        "project": "OMNIA",
        "architecture": "FIVE_LAYER_TRUST_CORE_V1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "isolated_package": "omnia_dev_engine/trust_core_v1",
        "preservation_mode": "ADDITIVE_ISOLATED_NON_DESTRUCTIVE",
        "actual_module_count": len(actual_modules),
        "actual_modules": actual_modules,
        "missing_from_disk": missing_from_disk,
        "unmapped_modules": unmapped_modules,
        "verified": False,
        "epistemic_state": "UNKNOWN_UNLESS_EXTERNALLY_ATTESTED",
        "layers": layers_detail,
    }

    out_json = reports_dir / "five_layers_mapping_0_28.json"
    out_md = reports_dir / "five_layers_mapping_0_28.md"

    out_json.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    md_lines = [
        "# نگاشت ماژول‌های OMNIA Trust Core v1 به معماری ۵ لایه‌ای",
        "",
        f"- **زمان ثبت (UTC):** {payload['generated_at_utc']}",
        "- **مسیر ایزوله:** `omnia_dev_engine/trust_core_v1`",
        f"- **تعداد ماژول‌های کشف‌شده روی دیسک:** {len(actual_modules)}",
        "- **وضعیت تأیید (`VERIFIED`):** `False`",
        "",
    ]
    for layer_name, info in layers_detail.items():
        md_lines.append(f"## {layer_name} ({info['module_count']} ماژول)")
        md_lines.append("")
        md_lines.append(f"{info['description']}")
        md_lines.append("")
        mods = info["modules"]
        if mods:
            for mod in mods:
                md_lines.append(f"- `{mod}`")
        else:
            md_lines.append("- *هنوز ماژول گواهی‌دهی خارجی ثبت نشده است (منتظر اتستیشن مستقل خارجی).*")
        md_lines.append("")

    out_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    print(
        json.dumps(
            {
                "json_report": out_json.relative_to(repo_root).as_posix(),
                "md_report": out_md.relative_to(repo_root).as_posix(),
                "actual_module_count": len(actual_modules),
                "unmapped_modules": unmapped_modules,
                "missing_from_disk": missing_from_disk,
                "layer_counts": {k: len(v) for k, v in FIVE_LAYER_MAP.items()},
                "verified": False,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
