from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import tarfile


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    pkg_dir = repo_root / "omnia_dev_engine" / "trust_core_v1"
    reports_dir = pkg_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    out_dir = Path.home() / "omnia_checkpoints"
    out_dir.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archive_path = out_dir / f"OMNIA_TRUST_CORE_V1_PHASES_0_28_{stamp}.tar.gz"
    manifest_path = out_dir / f"OMNIA_TRUST_CORE_V1_PHASES_0_28_{stamp}.sha256.json"
    report_json_path = reports_dir / "phases_0_28_status_report.json"
    report_md_path = reports_dir / "phases_0_28_status_report.md"

    excluded = {
        report_json_path.resolve(),
        report_md_path.resolve(),
        Path(__file__).resolve(),
    }

    source_files = sorted(
        p
        for p in pkg_dir.rglob("*")
        if p.is_file()
        and "__pycache__" not in p.parts
        and p.suffix != ".pyc"
        and p.resolve() not in excluded
    )

    file_digests: dict[str, str] = {
        p.relative_to(repo_root).as_posix(): sha256_file(p) for p in source_files
    }

    with tarfile.open(archive_path, "w:gz") as tar:
        for p in source_files:
            tar.add(p, arcname=p.relative_to(repo_root).as_posix())

    archive_digest = sha256_file(archive_path)
    generated_at = datetime.now(timezone.utc).isoformat()

    report_payload = {
        "project": "OMNIA",
        "target_stage": "TRUST_CORE_V1_PHASES_0_28",
        "generated_at_utc": generated_at,
        "preservation_mode": "ADDITIVE_ISOLATED_NON_DESTRUCTIVE",
        "isolated_package": "omnia_dev_engine/trust_core_v1",
        "expected_unit_tests_passed": 37,
        "verified": False,
        "implementation_complete": False,
        "checkpoint_archive": {
            "path": str(archive_path),
            "size_bytes": archive_path.stat().st_size,
            "sha256": archive_digest,
        },
        "file_count": len(file_digests),
        "files_sha256": file_digests,
    }

    report_json_path.write_text(
        json.dumps(report_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    md_lines = [
        "# گزارش وضعیت پیاده‌سازی OMNIA Trust Core v1 (فازهای ۰ تا ۲۸)",
        "",
        f"- **زمان ثبت (UTC):** {generated_at}",
        "- **مسیر ایزوله:** `omnia_dev_engine/trust_core_v1`",
        "- **سیاست حفظ دارایی‌ها:** افزایشی و غیرمخرب (بدون تغییر فایل‌ها و دیتابیس‌های قدیمی)",
        "- **وضعیت آزمون‌ها:** 37 آزمون واحد، منفی و لایه پلتفرم در سوئیت تست موجود",
        "- **وضعیت تأیید نهایی (`VERIFIED`):** `False` (نیازمند راستی‌آزمایی مستقل خارجی)",
        f"- **بسته Checkpoint:** `{archive_path}`",
        f"- **SHA-256 بسته:** `{archive_digest}`",
        "",
        "## فایل‌های ثبت‌شده با SHA-256",
    ]
    for rel, digest in file_digests.items():
        md_lines.append(f"- `{rel}`: `{digest}`")

    report_md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    manifest_payload = {
        "generated_at_utc": generated_at,
        "archive_path": str(archive_path),
        "archive_sha256": archive_digest,
        "verified": False,
        "files_sha256": file_digests,
    }
    manifest_path.write_text(
        json.dumps(manifest_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    print(
        json.dumps(
            {
                "archive": str(archive_path),
                "archive_sha256": archive_digest,
                "manifest": str(manifest_path),
                "report_json": str(report_json_path),
                "report_md": str(report_md_path),
                "files_tracked": len(file_digests),
                "verified": False,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
