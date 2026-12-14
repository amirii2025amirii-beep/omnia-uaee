from __future__ import annotations

import hashlib
import json
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    ckpt_dir = Path.home() / "omnia_checkpoints"
    archive_name = "OMNIA_TRUST_CORE_V1_PHASES_0_28_20261209T175712Z.tar.gz"
    manifest_name = "OMNIA_TRUST_CORE_V1_PHASES_0_28_20261209T175712Z.sha256.json"

    archive_path = ckpt_dir / archive_name
    manifest_path = ckpt_dir / manifest_name

    if not archive_path.is_file():
        raise FileNotFoundError(f"Archive not found: {archive_path}")
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_archive_sha = manifest.get("archive_sha256", "")
    actual_archive_sha = sha256_file(archive_path)
    archive_matches = (actual_archive_sha == expected_archive_sha) and bool(expected_archive_sha)

    expected_files: dict[str, str] = manifest.get("files_sha256", {})
    mismatched_files: list[str] = []
    missing_files: list[str] = []

    for rel_path, expected_digest in sorted(expected_files.items()):
        target = repo_root / rel_path
        if not target.is_file():
            missing_files.append(rel_path)
            continue
        actual_digest = sha256_file(target)
        if actual_digest != expected_digest:
            mismatched_files.append(rel_path)

    integrity_ok = archive_matches and not missing_files and not mismatched_files

    result = {
        "archive": str(archive_path),
        "manifest": str(manifest_path),
        "archive_sha256_matches": archive_matches,
        "actual_archive_sha256": actual_archive_sha,
        "expected_archive_sha256": expected_archive_sha,
        "tracked_files_checked": len(expected_files),
        "missing_files": missing_files,
        "mismatched_files": mismatched_files,
        "integrity_check_passed": integrity_ok,
        "verified": False,
        "epistemic_note": "Digest integrity check only; independent external attestation required for VERIFIED.",
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))

    if not integrity_ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
