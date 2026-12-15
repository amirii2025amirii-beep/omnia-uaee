#!/data/data/com.termux/files/usr/bin/python3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from omnia_dev_engine.trust_core_v1.autopilot import GovernedAutopilot, MissionStep
from omnia_dev_engine.trust_core_v1.evaluation_ledger import GovernedEvaluationLedger
from omnia_dev_engine.trust_core_v1.model_gateway import GovernedModelGateway
from omnia_dev_engine.trust_core_v1.model_provider import ProviderDescriptor
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

DB = Path.home() / ".omnia" / "first_real_mission.sqlite3"
MISTRAL_ENDPOINT = "https://api.mistral.ai/v1/chat/completions"


def main() -> int:
    DB.parent.mkdir(parents=True, exist_ok=True)
    rt = GovernedRuntime(db_path=str(DB))
    gw = GovernedModelGateway(runtime=rt)
    for provider_id, model in (("mistral-small", "mistral-small-latest"), ("mistral-large", "mistral-large-latest")):
        gw.register_provider(ProviderDescriptor(
            provider_id=provider_id,
            kind="HTTP_JSON",
            model=model,
            endpoint=MISTRAL_ENDPOINT,
            api_key_env="OMNIA_MISTRAL_KEY",
        ), allow=True)
    ledger = GovernedEvaluationLedger(rt)
    ledger.allow_recording()
    autopilot = GovernedAutopilot(
        runtime=rt, gateway=gw, evaluation_ledger=ledger,
        subject_id="human-operator", max_steps=3,
    )
    result = autopilot.run_mission(
        mission_id=f"first-real-mission",
        steps=[MissionStep(
            step_id="s1",
            kind="MODEL_EVALUATION",
            prompt="پایتخت استرالیا کدام شهر است؟ فقط نام شهر را بنویس.",
            providers=("mistral-small", "mistral-large"),
        )],
    )
    audit = rt.audit()
    lines = [
        f"MISSION: {result.mission_id}",
        f"STOPPED_REASON: {result.stopped_reason}",
        f"STEPS_EXECUTED: {result.steps_executed}/{result.steps_planned}",
        f"EVALUATIONS_RECORDED: {result.evaluations_recorded}",
        f"STEP_STATUSES: {', '.join(result.step_statuses)}",
        f"CHAIN_VALID: {audit['chain_valid']} SIGNATURES_VALID: {audit['signatures_valid']} RECEIPTS: {audit['receipt_count']}",
    ]
    print("\n".join(lines), file=sys.stderr)
    rt.close()
    return 0 if result.stopped_reason == "COMPLETED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
