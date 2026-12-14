from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any

from omnia_dev_engine.trust_core_v1.universal_data_model import canonical_digest

ALLOWED_VERDICTS: tuple[str, ...] = ("CONSENSUS", "PARTIAL_AGREEMENT", "DISAGREEMENT")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class ModelResponse:
    """A model output that already passed the governed path (EXECUTED receipt)."""

    provider_id: str
    text: str
    output_digest: str

    def __post_init__(self) -> None:
        if not self.provider_id.strip():
            raise ValueError("provider_id required")
        if not isinstance(self.text, str):
            raise ValueError("text must be a string")
        digest = self.output_digest.strip().lower()
        if not _HEX64.match(digest):
            raise ValueError(f"output_digest must be 64-hex sha256, got: {self.output_digest!r}")
        object.__setattr__(self, "output_digest", digest)

    @classmethod
    def from_gateway_result(cls, provider_id: str, result: dict[str, Any]) -> "ModelResponse":
        if result.get("status") != "EXECUTED":
            raise ValueError(f"REFUSING_UNGOVERNED_RESPONSE:{result.get('status')}")
        output = result.get("output") or {}
        text = output.get("text") if isinstance(output, dict) else None
        if not isinstance(text, str):
            raise ValueError("RESPONSE_TEXT_MISSING")
        return cls(provider_id=provider_id, text=text, output_digest=str(result.get("output_digest") or ""))


@dataclass(frozen=True)
class EvaluationRecord:
    evaluation_id: str
    responses: tuple[ModelResponse, ...]
    verdict: str
    agreement_ratio: float
    majority_providers: tuple[str, ...]
    evaluation_hash: str = field(init=False)

    def __post_init__(self) -> None:
        if not self.evaluation_id.strip():
            raise ValueError("evaluation_id required")
        if self.verdict not in ALLOWED_VERDICTS:
            raise ValueError(f"Invalid verdict: {self.verdict}")
        if not 0.0 <= self.agreement_ratio <= 1.0:
            raise ValueError("agreement_ratio out of range")
        payload = {
            "evaluation_id": self.evaluation_id,
            "verdict": self.verdict,
            "agreement_ratio": round(self.agreement_ratio, 4),
            "majority_providers": list(self.majority_providers),
            "responses": [
                {"provider_id": r.provider_id, "output_digest": r.output_digest}
                for r in self.responses
            ],
        }
        object.__setattr__(self, "evaluation_hash", canonical_digest(payload))


class ResponseEvaluator:
    """Independent evaluation of governed model outputs: consensus and disagreement detection."""

    def __init__(self, *, case_sensitive: bool = False) -> None:
        self._case_sensitive = bool(case_sensitive)

    @staticmethod
    def _normalize(text: str) -> str:
        return " ".join(text.split())

    def evaluate(self, *, evaluation_id: str, responses: tuple[ModelResponse, ...] | list[ModelResponse]) -> EvaluationRecord:
        if not evaluation_id.strip():
            raise ValueError("evaluation_id required")
        responses = tuple(responses)
        if len(responses) < 2:
            raise ValueError("NEED_AT_LEAST_TWO_RESPONSES")
        ids = [r.provider_id for r in responses]
        if len(set(ids)) != len(ids):
            raise ValueError("DUPLICATE_PROVIDER_IN_EVALUATION")

        def key(r: ModelResponse) -> str:
            text = self._normalize(r.text)
            return text if self._case_sensitive else text.casefold()

        groups: dict[str, list[ModelResponse]] = {}
        for r in responses:
            groups.setdefault(key(r), []).append(r)

        largest = max(len(g) for g in groups.values())
        ratio = largest / len(responses)
        majority = tuple(sorted(r.provider_id for g in groups.values() if len(g) == largest for r in g))

        if len(groups) == 1:
            verdict = "CONSENSUS"
        elif largest == 1:
            verdict = "DISAGREEMENT"
        else:
            verdict = "PARTIAL_AGREEMENT"

        return EvaluationRecord(
            evaluation_id=evaluation_id.strip(),
            responses=responses,
            verdict=verdict,
            agreement_ratio=ratio,
            majority_providers=majority,
        )
