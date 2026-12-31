from pathlib import Path
import json
import os

from jarvis.core.states import TaskState, transition
from jarvis.core.audit import AuditLog
from jarvis.models.gateway import ModelGateway
from jarvis.models.multi_model_engine import MultiModelEngine
from jarvis.models.evidence_engine import EvidenceEngine
from jarvis.models.intelligence_fusion import IntelligenceFusionEngine
from jarvis.tools.broker import ToolBroker

from omnia_dev_engine.integration.intelligence_pipeline import (
    UnifiedIntelligencePipeline,
)


class Orchestrator:
    def __init__(self, store, data_dir):
        self.store = store
        self.data_dir = Path(data_dir)
        self.audit = AuditLog(self.data_dir / "logs" / "audit.jsonl")

        self.gateway = ModelGateway()
        self.multi_model_engine = MultiModelEngine()

        self.intelligence_evidence = EvidenceEngine()
        self.intelligence_fusion = IntelligenceFusionEngine()

        self.intelligence_pipeline = UnifiedIntelligencePipeline(
            multi_model_engine=self.multi_model_engine,
            evidence_engine=self.intelligence_evidence,
            fusion_engine=self.intelligence_fusion,
        )

        self.tools = ToolBroker(
            self.data_dir / "workspace",
            self.audit,
        )

    def _move(self, tid, old, new):
        transition(old, new)
        self.store.set_state(tid, new.value)
        self.audit.record(
            "task.transition",
            tid,
            details={"from": old.value, "to": new.value},
        )

    def run_task(self, objective):
        tid = self.store.create_task(objective)
        state = TaskState.RECEIVED

        try:
            if not isinstance(objective, str) or not objective.strip():
                raise ValueError("OBJECTIVE_MUST_BE_NONEMPTY_TEXT")

            self._move(tid, state, TaskState.PLANNED)
            state = TaskState.PLANNED

            self._move(tid, state, TaskState.AUTHORIZED)
            state = TaskState.AUTHORIZED

            self._move(tid, state, TaskState.RUNNING)
            state = TaskState.RUNNING

            messages = [{"role": "user", "content": objective}]
            configured_targets = os.environ.get(
                "OMNIA_MULTI_MODEL_TARGETS", ""
            ).strip()

            multi_model_result = None
            model_outputs = []

            if configured_targets:
                targets = json.loads(configured_targets)

                if not isinstance(targets, list) or not 1 <= len(targets) <= 3:
                    raise ValueError(
                        "MULTI_MODEL_TARGETS_MUST_CONTAIN_1_TO_3_MODELS"
                    )

                live_permission = (
                    os.environ.get("OMNIA_ALLOW_LIVE_MODELS", "").strip()
                    == "1"
                )

                normalized_targets = []

                for target in targets:
                    if not isinstance(target, dict):
                        raise ValueError("INVALID_MULTI_MODEL_TARGET")

                    if set(target) - {"provider", "model", "allow_live"}:
                        raise ValueError(
                            "UNSUPPORTED_MULTI_MODEL_TARGET_FIELD"
                        )

                    provider = target.get("provider")
                    model = target.get("model")
                    requested_live = target.get("allow_live", False)

                    if not isinstance(provider, str) or not provider.strip():
                        raise ValueError("INVALID_MODEL_PROVIDER")

                    if not isinstance(model, str) or not model.strip():
                        raise ValueError("EXPLICIT_MODEL_NAME_REQUIRED")

                    if not isinstance(requested_live, bool):
                        raise ValueError("ALLOW_LIVE_MUST_BE_BOOLEAN")

                    if provider != "mock" and not (
                        live_permission and requested_live
                    ):
                        raise PermissionError(
                            "LIVE_MODEL_REQUIRES_ENV_AND_TARGET_PERMISSION"
                        )

                    normalized_targets.append({
                        "provider": provider,
                        "model": model,
                        "allow_live": requested_live and live_permission,
                    })

                multi_model_result = self.multi_model_engine.execute(
                    messages=messages,
                    targets=normalized_targets,
                    task_type="general",
                )

                successful_runs = [
                    run
                    for run in multi_model_result.runs
                    if run.status == "SUCCESS"
                ]

                if not successful_runs:
                    raise RuntimeError("NO_SUCCESSFUL_MODEL_OUTPUTS")

                for run in successful_runs:
                    provider = (run.provider or "").strip()
                    model = (run.model or "").strip()
                    text = (run.text or "").strip()

                    if not provider or not model:
                        raise ValueError("INVALID_MODEL_IDENTITY")

                    if not text:
                        raise ValueError(
                            "EMPTY_SUCCESSFUL_MODEL_RESPONSE"
                        )

                    model_outputs.append({
                        "provider": provider,
                        "model": model,
                        "claims": [{
                            "claim_id": "task-response",
                            "text": text,
                            "stance": "unknown",
                            "evidence_ids": [],
                        }],
                    })

                response_text = "\n\n".join(
                    f"[{item['provider']}:{item['model']}]\n"
                    f"{item['claims'][0]['text']}"
                    for item in model_outputs
                )

                response_provider = "multi_model"
                response_mocked = all(
                    run.mocked is True for run in successful_runs
                )

                execution_mode = "MULTI_MODEL"

            else:
                response = self.gateway.complete(messages)

                response_text = (response.text or "").strip()

                if not response_text:
                    raise RuntimeError("EMPTY_GATEWAY_RESPONSE")

                response_provider = response.provider
                response_mocked = response.mocked

                model_outputs.append({
                    "provider": response.provider,
                    "model": response.model,
                    "claims": [{
                        "claim_id": "task-response",
                        "text": response_text,
                        "stance": "unknown",
                        "evidence_ids": [],
                    }],
                })

                execution_mode = "SINGLE_GATEWAY"

            pipeline_result = self.intelligence_pipeline.process_preexecuted(
                claim=objective,
                evidence_items=[],
                model_outputs=model_outputs,
                model_result=(
                    multi_model_result
                    if multi_model_result is not None
                    else response
                ),
            )

            evidence_result = pipeline_result.evidence_result
            fused_result = pipeline_result.fused_result

            intelligence_metadata = {
                "execution_mode": execution_mode,
                "pipeline_stages": list(pipeline_result.stages),
                "model_count": fused_result.model_count,
                "claim_count": fused_result.claim_count,
                "fusion_status": fused_result.status,
                "agreement_count": fused_result.agreement_count,
                "conflict_count": fused_result.conflict_count,
                "evidence_status": evidence_result.status,
                "verification_status": (
                    evidence_result.verification_status
                ),
                "trust_promotion": "DISABLED",
                "live_permission": (
                    os.environ.get(
                        "OMNIA_ALLOW_LIVE_MODELS", ""
                    ).strip() == "1"
                ),
            }

            self.audit.record(
                "task.intelligence_fused",
                tid,
                decision="UNKNOWN",
                details=intelligence_metadata,
            )

            self._move(tid, state, TaskState.VALIDATING)
            state = TaskState.VALIDATING

            self._move(tid, state, TaskState.COMPLETED)

            self.audit.record(
                "task.completed",
                tid,
                details={
                    "provider": response_provider,
                    "mocked": response_mocked,
                    "execution_mode": execution_mode,
                },
            )

            return {
                "task_id": tid,
                "status": "COMPLETED",
                "summary": response_text,
                "mocked": response_mocked,
                "intelligence": intelligence_metadata,
            }

        except Exception as exc:
            error_type = type(exc).__name__
            error_codes = {
                "ValueError": "VALIDATION_ERROR",
                "JSONDecodeError": "INVALID_TARGET_JSON",
                "PermissionError": "PERMISSION_DENIED",
                "RuntimeError": "EXECUTION_EMPTY_OR_FAILED",
            }
            error_code = error_codes.get(error_type, "UNCLASSIFIED_ERROR")
            try:
                self.store.set_state(tid, TaskState.FAILED.value)
            except Exception:
                pass
            self.audit.record(
                "task.failed",
                tid,
                decision="ERROR",
                details={
                    "error_type": error_type,
                    "error_code": error_code,
                },
            )
            return {
                "task_id": tid,
                "status": "FAILED",
                "summary": error_type,
            }
