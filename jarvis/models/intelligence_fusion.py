from dataclasses import dataclass


@dataclass(frozen=True)
class FusedClaim:
    claim_id: str
    text: str
    status: str
    supporting_models: tuple
    contradicting_models: tuple
    unknown_models: tuple
    evidence_ids: tuple
    verification_status: str


@dataclass(frozen=True)
class FusionResult:
    status: str
    claims: tuple
    model_count: int
    claim_count: int
    agreement_count: int
    conflict_count: int
    audit: tuple


class IntelligenceFusionEngine:
    """
    OMNIA Intelligence Fusion Engine.

    Fuses explicitly structured claims from multiple model outputs.
    Model agreement is not proof of factual correctness.
    """

    MAX_MODELS = 10
    MAX_CLAIMS_PER_MODEL = 100

    STANCES = {"supports", "contradicts", "unknown"}

    def fuse(self, model_outputs):
        if not isinstance(model_outputs, list) or not model_outputs:
            raise ValueError("MODEL_OUTPUTS_REQUIRED")

        if len(model_outputs) > self.MAX_MODELS:
            raise ValueError("MODEL_LIMIT_EXCEEDED")

        models = set()
        grouped = {}

        for output in model_outputs:
            if not isinstance(output, dict):
                raise ValueError("INVALID_MODEL_OUTPUT")

            if set(output) != {"provider", "model", "claims"}:
                raise ValueError("INVALID_MODEL_OUTPUT_FIELDS")

            provider = output["provider"]
            model = output["model"]
            claims = output["claims"]

            if not isinstance(provider, str) or not provider.strip():
                raise ValueError("INVALID_PROVIDER")

            if not isinstance(model, str) or not model.strip():
                raise ValueError("INVALID_MODEL")

            model_key = provider.strip() + ":" + model.strip()

            if model_key in models:
                raise ValueError("DUPLICATE_MODEL")

            models.add(model_key)

            if not isinstance(claims, list):
                raise ValueError("CLAIMS_MUST_BE_A_LIST")

            if len(claims) > self.MAX_CLAIMS_PER_MODEL:
                raise ValueError("CLAIM_LIMIT_EXCEEDED")

            seen_claims = set()

            for claim in claims:
                if not isinstance(claim, dict):
                    raise ValueError("INVALID_CLAIM")

                if set(claim) != {
                    "claim_id", "text", "stance", "evidence_ids"
                }:
                    raise ValueError("INVALID_CLAIM_FIELDS")

                claim_id = claim["claim_id"]
                text = claim["text"]
                stance = claim["stance"]
                evidence_ids = claim["evidence_ids"]

                if not isinstance(claim_id, str) or not claim_id.strip():
                    raise ValueError("INVALID_CLAIM_ID")

                if claim_id in seen_claims:
                    raise ValueError("DUPLICATE_CLAIM_IN_MODEL")

                seen_claims.add(claim_id)

                if not isinstance(text, str) or not text.strip():
                    raise ValueError("INVALID_CLAIM_TEXT")

                if stance not in self.STANCES:
                    raise ValueError("INVALID_STANCE")

                if not isinstance(evidence_ids, list):
                    raise ValueError("INVALID_EVIDENCE_IDS")

                if any(
                    not isinstance(item, str) or not item.strip()
                    for item in evidence_ids
                ):
                    raise ValueError("INVALID_EVIDENCE_ID")

                if len(set(evidence_ids)) != len(evidence_ids):
                    raise ValueError("DUPLICATE_EVIDENCE_ID")

                group = grouped.setdefault(
                    claim_id,
                    {"texts": set(), "supports": [], "contradicts": [],
                     "unknown": [], "evidence": []}
                )

                group["texts"].add(text.strip())

                if stance == "supports":
                    group["supports"].append(model_key)
                elif stance == "contradicts":
                    group["contradicts"].append(model_key)
                else:
                    group["unknown"].append(model_key)

                group["evidence"].extend(evidence_ids)

        fused = []
        audit = []

        for claim_id, group in sorted(grouped.items()):
            supports = tuple(group["supports"])
            contradicts = tuple(group["contradicts"])
            unknown = tuple(group["unknown"])

            if len(group["texts"]) > 1:
                status = "CLAIM_TEXT_DIVERGENCE"
            elif supports and contradicts:
                status = "CONFLICTED"
            elif supports and not unknown:
                status = "MODEL_CONSENSUS_SUPPORT"
            elif contradicts and not unknown:
                status = "MODEL_CONSENSUS_CONTRADICTION"
            elif supports or contradicts:
                status = "PARTIAL_AGREEMENT"
            else:
                status = "UNKNOWN"

            evidence_ids = tuple(sorted(set(group["evidence"])))

            fused_claim = FusedClaim(
                claim_id=claim_id,
                text=" | ".join(sorted(group["texts"])),
                status=status,
                supporting_models=supports,
                contradicting_models=contradicts,
                unknown_models=unknown,
                evidence_ids=evidence_ids,
                verification_status="NOT_INDEPENDENTLY_VERIFIED",
            )

            fused.append(fused_claim)
            audit.append(
                claim_id + ":" + status
                + ":models=" + str(len(supports) + len(contradicts) + len(unknown))
                + ":evidence=" + str(len(evidence_ids))
            )

        agreement_count = sum(
            item.status == "MODEL_CONSENSUS_SUPPORT"
            for item in fused
        )

        conflict_count = sum(
            item.status in ("CONFLICTED", "CLAIM_TEXT_DIVERGENCE")
            for item in fused
        )

        return FusionResult(
            status="COMPLETED",
            claims=tuple(fused),
            model_count=len(models),
            claim_count=len(fused),
            agreement_count=agreement_count,
            conflict_count=conflict_count,
            audit=tuple(audit),
        )
