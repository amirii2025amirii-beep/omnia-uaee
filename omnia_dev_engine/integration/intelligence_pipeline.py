from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from jarvis.models.evidence_engine import EvidenceEngine
from jarvis.models.intelligence_fusion import IntelligenceFusionEngine
from jarvis.models.multi_model_engine import MultiModelEngine
from jarvis.models.execution_engine import ExecutionEngine


@dataclass
class IntelligencePipelineResult:
    model_result: Any
    evidence_result: Any
    fused_result: Any
    stages: tuple[str, ...]


class UnifiedIntelligencePipeline:
    def __init__(
        self,
        *,
        execution_engine: Any = None,
        multi_model_engine: Any = None,
        evidence_engine: Any = None,
        fusion_engine: Any = None,
    ):
        self.execution_engine = execution_engine or ExecutionEngine()

        self.multi_model = (
            multi_model_engine
            or MultiModelEngine(execution_engine=self.execution_engine)
        )

        self.evidence = evidence_engine or EvidenceEngine()
        self.fusion = fusion_engine or IntelligenceFusionEngine()

    def _to_fusion_outputs(
        self,
        *,
        claim: str,
        claim_id: str,
        model_result: Any,
        evidence_result: Any,
    ) -> list[dict[str, Any]]:
        outputs = []
        seen_models = set()

        evidence_ids = list(
            dict.fromkeys(evidence_result.evidence_ids)
        )

        for run in model_result.runs:
            if run.status != "SUCCESS":
                continue

            provider = (run.provider or "").strip()
            model = (run.model or "").strip()
            text = (run.text or "").strip()

            if not provider or not model:
                raise ValueError("INVALID_MODEL_IDENTITY")

            if not text:
                raise ValueError("EMPTY_SUCCESSFUL_MODEL_RESPONSE")

            key = (provider, model)

            if key in seen_models:
                raise ValueError("DUPLICATE_MODEL")

            seen_models.add(key)

            outputs.append({
                "provider": provider,
                "model": model,
                "claims": [{
                    "claim_id": claim_id,
                    "text": text,
                    "stance": "unknown",
                    "evidence_ids": evidence_ids,
                }],
            })

        if not outputs:
            raise RuntimeError("NO_SUCCESSFUL_MODEL_OUTPUTS")

        return outputs

    def process_preexecuted(
        self,
        *,
        claim: Any,
        evidence_items: Any,
        model_outputs: list[dict[str, Any]],
        model_result: Any = None,
    ) -> IntelligencePipelineResult:
        if not isinstance(model_outputs, list) or not model_outputs:
            raise ValueError("MODEL_OUTPUTS_MUST_BE_NONEMPTY_LIST")

        evidence_result = self.evidence.assess(
            claim=claim,
            evidence_items=evidence_items,
        )

        fused_result = self.fusion.fuse(model_outputs)

        return IntelligencePipelineResult(
            model_result=model_result,
            evidence_result=evidence_result,
            fused_result=fused_result,
            stages=(
                "PREEXECUTED_MODEL_RESULTS",
                "EVIDENCE_ASSESSMENT",
                "INTELLIGENCE_FUSION",
            ),
        )

    def process(
        self,
        *,
        claim: Any,
        evidence_items: Any,
        messages: Any,
        targets: Any,
        task_type: str = "general",
    ) -> IntelligencePipelineResult:
        safe_targets = [
            ({**target, "allow_live": False} if isinstance(target, dict) else target)
            for target in targets
        ] if isinstance(targets, list) else targets

        model_result = self.multi_model.execute(
            messages=messages,
            targets=safe_targets,
            task_type=task_type,
        )

        evidence_result = self.evidence.assess(
            claim=claim,
            evidence_items=evidence_items,
        )

        fusion_inputs = self._to_fusion_outputs(
            claim=claim,
            claim_id="C1",
            model_result=model_result,
            evidence_result=evidence_result,
        )

        fused_result = self.fusion.fuse(fusion_inputs)

        return IntelligencePipelineResult(
            model_result=model_result,
            evidence_result=evidence_result,
            fused_result=fused_result,
            stages=(
                "MULTI_MODEL_EXECUTION",
                "EVIDENCE_ASSESSMENT",
                "INTELLIGENCE_FUSION",
            ),
        )


pipeline = UnifiedIntelligencePipeline()


def run_pipeline(payload: dict) -> IntelligencePipelineResult:
    if not isinstance(payload, dict):
        raise TypeError("Pipeline payload must be a dict")

    return pipeline.process(**payload)
