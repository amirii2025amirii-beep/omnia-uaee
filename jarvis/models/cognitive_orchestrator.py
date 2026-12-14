from dataclasses import dataclass

from jarvis.models.multi_model_engine import MultiModelEngine
from jarvis.models.intelligence_fusion import IntelligenceFusionEngine
from jarvis.models.evidence_engine import EvidenceEngine


@dataclass(frozen=True)
class CognitiveResult:
    status: str
    execution: object
    fusion: object
    assessments: tuple
    audit: tuple


class CognitiveOrchestrator:

    MAX_CLAIM_GROUPS = 100

    def __init__(
        self,
        multi_model_engine=None,
        fusion_engine=None,
        evidence_engine=None,
    ):
        self.multi_model = multi_model_engine or MultiModelEngine()
        self.fusion_engine = fusion_engine or IntelligenceFusionEngine()
        self.evidence_engine = evidence_engine or EvidenceEngine()

    def run(
        self,
        messages,
        targets,
        structured_claims,
        evidence_by_claim=None,
        task_type="general",
    ):
        if not isinstance(structured_claims, list):
            raise ValueError("STRUCTURED_CLAIMS_REQUIRED")

        if len(structured_claims) > self.MAX_CLAIM_GROUPS:
            raise ValueError("CLAIM_GROUP_LIMIT_EXCEEDED")

        if evidence_by_claim is None:
            evidence_by_claim = {}

        if not isinstance(evidence_by_claim, dict):
            raise ValueError("EVIDENCE_MAP_MUST_BE_A_DICTIONARY")

        execution = self.multi_model.execute(
            messages=messages,
            targets=targets,
            task_type=task_type,
        )

        successful_runs = {
            run.provider + ":" + str(run.model)
            for run in execution.runs
            if run.status == "SUCCESS"
        }

        if not successful_runs:
            return CognitiveResult(
                status="NO_SUCCESSFUL_MODEL_EXECUTION",
                execution=execution,
                fusion=None,
                assessments=(),
                audit=("NO_SUCCESSFUL_MODEL_EXECUTION",),
            )

        filtered_claims = []

        for output in structured_claims:
            if not isinstance(output, dict):
                raise ValueError("INVALID_STRUCTURED_MODEL_OUTPUT")

            if set(output) != {"provider", "model", "claims"}:
                raise ValueError("INVALID_STRUCTURED_MODEL_OUTPUT_FIELDS")

            model_key = output["provider"] + ":" + output["model"]

            if model_key in successful_runs:
                filtered_claims.append(output)

        if not filtered_claims:
            return CognitiveResult(
                status="STRUCTURED_CLAIMS_NOT_AVAILABLE",
                execution=execution,
                fusion=None,
                assessments=(),
                audit=("NO_MATCHING_STRUCTURED_CLAIMS",),
            )

        fusion = self.fusion_engine.fuse(filtered_claims)

        assessments = []
        audit = []

        for fused_claim in fusion.claims:
            evidence_items = evidence_by_claim.get(
                fused_claim.claim_id, []
            )

            assessment = self.evidence_engine.assess(
                fused_claim.text,
                evidence_items,
            )

            assessments.append(assessment)

            audit.append(
                fused_claim.claim_id
                + ":fusion=" + fused_claim.status
                + ":evidence=" + assessment.status
                + ":verification="
                + assessment.verification_status
            )

        status = (
            "COMPLETED"
            if execution.status == "SUCCESS"
            else "PARTIAL_COMPLETION"
        )

        return CognitiveResult(
            status=status,
            execution=execution,
            fusion=fusion,
            assessments=tuple(assessments),
            audit=tuple(audit),
        )
