from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import hmac
import json
from typing import Any


DEFAULT_EPISTEMIC_STATE = "UNKNOWN_UNLESS_EXTERNALLY_ATTESTED"


def _parse_iso_utc(ts: str) -> datetime:
    if not isinstance(ts, str) or not ts.strip():
        raise ValueError("INVALID_TIMESTAMP_EMPTY")
    normalized = ts.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        raise ValueError("TIMESTAMP_MISSING_TIMEZONE")
    return dt.astimezone(timezone.utc)


def canonical_attestation_digest(record: dict[str, Any]) -> str:
    """Compute deterministic SHA-256 over attestation fields excluding signature."""
    payload = {k: v for k, v in record.items() if k != "signature"}
    canonical_bytes = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical_bytes).hexdigest()


def sign_attestation_hmac_sha256(record: dict[str, Any], secret_key: bytes | str) -> str:
    """Generate a hex HMAC-SHA256 signature over the canonical attestation digest."""
    key_bytes = secret_key.encode("utf-8") if isinstance(secret_key, str) else secret_key
    digest = canonical_attestation_digest(record).encode("utf-8")
    return hmac.new(key_bytes, digest, hashlib.sha256).hexdigest()


@dataclass
class ReplayGuard:
    """Tracks seen attestation record IDs and nonces to block replay attacks."""

    seen_record_ids: set[str] = field(default_factory=set)
    seen_nonces: set[str] = field(default_factory=set)

    def check_and_record(self, record_id: str, nonce: str | None) -> tuple[bool, list[str]]:
        reasons: list[str] = []
        if not record_id or not isinstance(record_id, str):
            reasons.append("MISSING_RECORD_ID")
        elif record_id in self.seen_record_ids:
            reasons.append(f"REPLAY_RECORD_ID:{record_id}")

        if nonce is not None:
            if not isinstance(nonce, str) or not nonce.strip():
                reasons.append("INVALID_NONCE")
            elif nonce in self.seen_nonces:
                reasons.append(f"REPLAY_NONCE:{nonce}")

        if reasons:
            return False, reasons

        self.seen_record_ids.add(record_id)
        if nonce is not None:
            self.seen_nonces.add(nonce)
        return True, []


def verify_signed_external_attestation(
    record: dict[str, Any],
    *,
    expected_checkpoint_sha256: str,
    secret_key: bytes | str,
    evaluated_at_utc: str,
    replay_guard: ReplayGuard | None = None,
    max_age_seconds: int = 3600,
    max_future_skew_seconds: int = 120,
) -> dict[str, Any]:
    """Verify signature, checkpoint binding, freshness/expiry, and replay safety."""
    reasons: list[str] = []

    if not isinstance(record, dict):
        return {
            "accepted": False,
            "verified": False,
            "epistemic_state": DEFAULT_EPISTEMIC_STATE,
            "reasons": ["RECORD_MUST_BE_DICT"],
        }

    # 1. Prohibit self-attestation or consensus shortcuts
    guarantees = record.get("non_self_referential_guarantees") or {}
    for flag in ("self_attested", "model_consensus_used", "legacy_mutated"):
        if guarantees.get(flag) is not False:
            reasons.append(f"PROHIBITED_GUARANTEE_FLAG:{flag}")

    # 2. Verify checkpoint binding
    actual_sha = str(record.get("reference_checkpoint_sha256", "")).strip().lower()
    if actual_sha != expected_checkpoint_sha256.strip().lower():
        reasons.append("CHECKPOINT_SHA256_MISMATCH")

    # 3. Verify timestamps and freshness window
    try:
        eval_dt = _parse_iso_utc(evaluated_at_utc)
        created_dt = _parse_iso_utc(str(record.get("created_at_utc", "")))
        age_sec = (eval_dt - created_dt).total_seconds()
        if age_sec > max_age_seconds:
            reasons.append("ATTESTATION_EXPIRED_BY_AGE")
        if age_sec < -max_future_skew_seconds:
            reasons.append("ATTESTATION_TIMESTAMP_IN_FUTURE")

        expires_at = record.get("expires_at_utc")
        if expires_at is not None:
            exp_dt = _parse_iso_utc(str(expires_at))
            if eval_dt >= exp_dt:
                reasons.append("ATTESTATION_PAST_EXPIRES_AT")
    except ValueError as exc:
        reasons.append(f"TIMESTAMP_ERROR:{exc}")

    # 4. Replay protection
    record_id = str(record.get("record_id", ""))
    nonce = record.get("nonce")
    if replay_guard is not None:
        ok_replay, replay_reasons = replay_guard.check_and_record(record_id, nonce)
        if not ok_replay:
            reasons.extend(replay_reasons)

    # 5. Constant-time HMAC-SHA256 verification over canonical digest
    provided_sig = record.get("signature")
    expected_sig = sign_attestation_hmac_sha256(record, secret_key)
    if not isinstance(provided_sig, str) or not provided_sig:
        reasons.append("MISSING_SIGNATURE")
    elif not hmac.compare_digest(provided_sig.lower(), expected_sig.lower()):
        reasons.append("INVALID_SIGNATURE")

    accepted = len(reasons) == 0
    return {
        "accepted": accepted,
        # Remains False here; epistemic promotion requires explicit EXT-GATE-05 policy evaluation
        "verified": False,
        "epistemic_state": DEFAULT_EPISTEMIC_STATE,
        "canonical_digest": canonical_attestation_digest(record),
        "reasons": reasons,
    }
