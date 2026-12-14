from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Evidence:
    evidence_id: str
    source: str
    excerpt: str
    relation: str
    independence_group: str


@dataclass(frozen=True)
class ClaimAssessment:
    claim: str
    status: str
    supporting: int
    contradicting: int
    independent_sources: int
    evidence_ids: tuple
    verification_status: str


class EvidenceEngine:
    """
    OMNIA Evidence Intelligence Engine.

    Evaluates explicitly supplied evidence records.
    Does not independently establish factual truth.
    Never upgrades a claim to VERIFIED automatically.
    """

    MAX_EVIDENCE = 100

    RELATIONS = {"supports", "contradicts"}

    def assess(self, claim, evidence_items):
        if not isinstance(claim, str) or not claim.strip():
            raise ValueError("CLAIM_REQUIRED")

        if not isinstance(evidence_items, list):
            raise ValueError("EVIDENCE_MUST_BE_A_LIST")

        if len(evidence_items) > self.MAX_EVIDENCE:
            raise ValueError("EVIDENCE_LIMIT_EXCEEDED")

        seen_ids = set()
        valid = []

        for item in evidence_items:
            if not isinstance(item, dict):
                raise ValueError("INVALID_EVIDENCE_RECORD")

            required = {
                "evidence_id",
                "source",
                "excerpt",
                "relation",
                "independence_group",
            }

            if set(item) != required:
                raise ValueError("INVALID_EVIDENCE_FIELDS")

            for field in required:
                value = item[field]
                if not isinstance(value, str) or not value.strip():
                    raise ValueError("INVALID_EVIDENCE_VALUE")

            evidence_id = item["evidence_id"]

            if evidence_id in seen_ids:
                raise ValueError("DUPLICATE_EVIDENCE_ID")

            seen_ids.add(evidence_id)

            if item["relation"] not in self.RELATIONS:
                raise ValueError("INVALID_EVIDENCE_RELATION")

            valid.append(Evidence(**item))

        supporting = [
            item for item in valid
            if item.relation == "supports"
        ]

        contradicting = [
            item for item in valid
            if item.relation == "contradicts"
        ]

        independent_sources = len({
            item.independence_group for item in valid
        })

        if supporting and contradicting:
            status = "CONFLICTED"
        elif supporting:
            status = "SUPPORTED"
        elif contradicting:
            status = "CONTRADICTED"
        else:
            status = "UNKNOWN"

        return ClaimAssessment(
            claim=claim.strip(),
            status=status,
            supporting=len(supporting),
            contradicting=len(contradicting),
            independent_sources=independent_sources,
            evidence_ids=tuple(item.evidence_id for item in valid),
            verification_status="NOT_INDEPENDENTLY_VERIFIED",
        )
