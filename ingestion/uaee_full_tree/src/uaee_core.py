from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass(frozen=True)
class Evidence:
    evidence_id: str
    source: str
    claim_id: str
    observed_at: datetime
    content_hash: str
    provenance: Optional[str] = None


def validate_evidence(item: Evidence) -> bool:
    required = (
        item.evidence_id,
        item.source,
        item.claim_id,
        item.content_hash,
    )
    return all(bool(value and str(value).strip()) for value in required)

import hashlib


def sha256_text(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()

def verify_content_hash(content: str, expected_hash: str) -> bool:
    return sha256_text(content) == expected_hash
