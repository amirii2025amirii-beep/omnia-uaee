from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path


def main() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    pkg_dir = repo_root / "omnia_dev_engine" / "trust_core_v1"
    reports_dir = pkg_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    checkpoint_ref_path = reports_dir / "phases_0_28_status_report.json"
    checkpoint_sha256: str | None = None
    checkpoint_archive: str | None = None
    if checkpoint_ref_path.is_file():
        ckpt_data = json.loads(checkpoint_ref_path.read_text(encoding="utf-8"))
        ckpt_arch = ckpt_data.get("checkpoint_archive", {})
        checkpoint_sha256 = ckpt_arch.get("sha256")
        checkpoint_archive = ckpt_arch.get("path")

    gates = [
        {
            "gate_id": "EXT-GATE-01",
            "title": "Independent Cryptographic & Digest Attestation",
            "title_fa": "اتستیشن مستقل دایجست و یکپارچگی رمزنگارانه",
            "requirement": "یک مرجع یا محیط ارزیابی مستقل خارجی، هش SHA-256 بسته checkpoint و فایل‌های کلیدی را بازتولید و امضا کند.",
            "status": "PENDING_EXTERNAL_ATTESTATION",
            "verified": False,
        },
        {
            "gate_id": "EXT-GATE-02",
            "title": "Adversarial & Negative Test Replication",
            "title_fa": "بازتولید مستقل آزمون‌های منفی و سناریوهای خصمانه",
            "requirement": "سناریوهای جعل، داده کهنه، تناقض زمانی و نقض سیاست Default-Deny در یک محیط ایزولهٔ مستقل اجرا و راستی‌آزمایی شوند.",
            "status": "PENDING_EXTERNAL_ATTESTATION",
            "verified": False,
        },
        {
            "gate_id": "EXT-GATE-03",
            "title": "Non-Self-Referential Audit Trail Verification",
            "title_fa": "راستی‌آزمایی زنجیره شواهد بدون خودارجاعی یا اجماع مدل‌ها",
            "requirement": "گراف تبارشناسی و رسیدها بدون اتکا به تأیید خودکار مدل یا اجماع همتا، توسط ناظر یا ابزار مستقل بررسی شوند.",
            "status": "PENDING_EXTERNAL_ATTESTATION",
            "verified": False,
        },
        {
            "gate_id": "EXT-GATE-04",
            "title": "Cross-Session & Long-Horizon Drift Audit",
            "title_fa": "ممیزی تداوم بین‌جلسه‌ای و انحراف در افق زمانی بلند",
            "requirement": "پایداری وضعیت، جلوگیری از نشت حالت بین‌جلسه‌ای و رفتار در افق زمانی بلند با داده‌های آزمون خارجی سنجیده شود.",
            "status": "PENDING_EXTERNAL_ATTESTATION",
            "verified": False,
        },
        {
            "gate_id": "EXT-GATE-05",
            "title": "External Sign-Off & Epistemic Promotion Rule",
            "title_fa": "امضای رسمی خارجی و ضابطه ارتقای وضعیت از UNKNOWN",
            "requirement": "صرفاً پس از ثبت گواهی امضاشده خارجی برای دروازه‌های مرتبط، امکان تغییر وضعیت مؤلفهٔ گواهی‌شده بررسی شود؛ بدون گواهی خارجی، مقدار verified همواره False است.",
            "status": "PENDING_EXTERNAL_ATTESTATION",
            "verified": False,
        },
    ]

    generated_at = datetime.now(timezone.utc).isoformat()
    payload = {
        "project": "OMNIA",
        "target_layer": "5_External_Intelligence",
        "source_scope": "PHASES_0_TO_28",
        "generated_at_utc": generated_at,
        "isolated_package": "omnia_dev_engine/trust_core_v1",
        "preservation_mode": "ADDITIVE_ISOLATED_NON_DESTRUCTIVE",
        "reference_checkpoint_archive": checkpoint_archive,
        "reference_checkpoint_sha256": checkpoint_sha256,
        "prohibitions": [
            "NO_SELF_ATTESTATION",
            "NO_MODEL_CONSENSUS_AS_VERIFICATION",
            "NO_MUTATION_OF_LEGACY_TRUST_CORE_OR_OADP_LIVE",
        ],
        "verified": False,
        "epistemic_state": "UNKNOWN_UNLESS_EXTERNALLY_ATTESTED",
        "gates": gates,
    }

    out_json = reports_dir / "layer5_attestation_gates_checklist.json"
    out_md = reports_dir / "layer5_attestation_gates_checklist.md"

    out_json.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    md_lines = [
        "# چک‌لیست دروازه‌های راستی‌آزمایی مستقل خارجی — لایه پنجم (5_External_Intelligence)",
        "",
        f"- **زمان ثبت (UTC):** {generated_at}",
        "- **مسیر ایزوله:** `omnia_dev_engine/trust_core_v1`",
        f"- **بسته مرجع:** `{checkpoint_archive or 'N/A'}`",
        f"- **SHA-256 بسته مرجع:** `{checkpoint_sha256 or 'N/A'}`",
        "- **وضعیت تأیید (`VERIFIED`):** `False`",
        "- **حالت معرفتی:** `UNKNOWN_UNLESS_EXTERNALLY_ATTESTED`",
        "",
        "## قواعد منع مطلق",
        "- ممنوعیت خودتأییدی یا اعتباربخشی درونی به‌جای گواهی خارجی.",
        "- ممنوعیت استفاده از اجماع چند مدل به‌عنوان راستی‌آزمایی.",
        "- عدم تغییر فایل‌ها و دیتابیس‌های قدیمی (`Trust Core` و `oadp_live`).",
        "",
        "## دروازه‌های راستی‌آزمایی مستقل خارجی",
    ]
    for g in gates:
        md_lines.extend(
            [
                f"### {g['gate_id']}: {g['title_fa']} (`{g['title']}`)",
                f"- **الزام:** {g['requirement']}",
                f"- **وضعیت فعلی:** `{g['status']}`",
                f"- **verified:** `{g['verified']}`",
                "",
            ]
        )

    out_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    print(
        json.dumps(
            {
                "json_checklist": out_json.relative_to(repo_root).as_posix(),
                "md_checklist": out_md.relative_to(repo_root).as_posix(),
                "reference_checkpoint_sha256": checkpoint_sha256,
                "gate_count": len(gates),
                "verified": False,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
