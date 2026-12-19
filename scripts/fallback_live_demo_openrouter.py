#!/usr/bin/env python3
"""Phase 74b: LIVE fallback demo — OpenRouter provider chain over signed receipts.

Proves the Phase 74 GovernedProviderFallbackChain against the real OpenRouter
API: the planner asks flow through a two-provider chain
(nvidia/nemotron-3.5-lightning:free -> meta-llama/llama-3.3-70b-instruct:free).
If the first provider rate-limits (429) or errors transiently, the chain
switches to the second provider and the plan still completes.

Trust properties:
- The API key comes ONLY from OMNIA_OPENROUTER_KEY (fail-closed exit 2).
- Every attempt on every provider is a governed execution with its own signed
  receipt on the model ledger — the ASK_TRAIL shows exactly which provider
  served each planner ask, and the ledger keeps the failed attempts too.
- max_attempts_per_provider=1: one live shot per provider per ask, so the
  demo visibly exercises the fallback (no silent retries of the same model).
- Plan steps stay SIMULATED and fail-closed exactly like Phase 73.
- Exit code 0 only when the whole plan executed under the governed runtime.
"""
from __future__ import annotations

import json
import os
import sys
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from omnia_dev_engine.trust_core_v1.governed_planner import GovernedPlanner
from omnia_dev_engine.trust_core_v1.model_fallback import GovernedProviderFallbackChain
from omnia_dev_engine.trust_core_v1.model_gateway import GovernedModelGateway
from omnia_dev_engine.trust_core_v1.model_provider import ProviderDescriptor
from omnia_dev_engine.trust_core_v1.plan_executor import PlanExecutor
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY_ENV = "OMNIA_OPENROUTER_KEY"
ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
PROVIDERS = (
    ("openrouter-nemotron", "nvidia/nemotron-3.5-lightning:free"),
    ("openrouter-llama", "meta-llama/llama-3.3-70b-instruct:free"),
)
_OMNIA_DIR = os.path.join(os.path.expanduser("~"), ".omnia")
DB_PATH = os.path.join(_OMNIA_DIR, "fallback_live_demo.sqlite3")
DB_MODEL_PATH = os.path.join(_OMNIA_DIR, "fallback_live_demo_model.sqlite3")

DEFAULT_GOAL = (
    "یک پلن سه‌مرحله‌ای فقط با گام‌های SIMULATED بساز که ترتیب وابستگی "
    "گام‌ها را برای آماده‌سازی یک گزارش ساده نشان می‌دهد."
)


def _model_text(result: dict) -> str:
    out = result.get("output")
    text = out.get("text") if isinstance(out, dict) else None
    if not isinstance(text, str) or not text.strip():
        raise RuntimeError("EMPTY_MODEL_TEXT")
    return text


def main() -> int:
    if not os.environ.get(KEY_ENV):
        print("API_KEY_MISSING", file=sys.stderr)
        return 2
    goal = " ".join(sys.argv[1:]).strip() or DEFAULT_GOAL

    os.makedirs(_OMNIA_DIR, exist_ok=True)

    # --- Runtime 1: plan steps. SIMULATED registered BEFORE anything else. ---
    rt = GovernedRuntime(db_path=DB_PATH)
    rt.add_rule(PolicyRule(
        rule_id="ALLOW-PLAN-STEP-SIMULATED",
        action_type="PLAN_STEP",
        risk_level="LOW",
        verdict="ALLOW",
        allowed_scopes=("plan-execution",),
        requires_human_approval=False,
    ))

    def sim_handler(arguments: dict) -> dict:
        return {
            "status": "SIMULATED_NO_LIVE_EXEC",
            "description": str(arguments.get("description", "")),
        }

    rt.register_executor("SIMULATED", sim_handler)

    # --- Runtime 2: planner model calls over the fallback chain. ---
    rt_model = GovernedRuntime(db_path=DB_MODEL_PATH)
    gw_model = GovernedModelGateway(runtime=rt_model)
    for provider_id, model in PROVIDERS:
        gw_model.register_provider(
            ProviderDescriptor(
                provider_id=provider_id,
                kind="HTTP_JSON",
                model=model,
                endpoint=ENDPOINT,
                api_key_env=KEY_ENV,
            ),
            allow=True,
        )

    chain = GovernedProviderFallbackChain(
        gw_model,
        tuple(pid for pid, _ in PROVIDERS),
        max_attempts_per_provider=1,
        backoff_seconds=1.0,
        execution_id_prefix="live-fallback",
    )

    ask_seq = {"n": 0}
    ask_trail: list[dict] = []

    def ask(prompt: str) -> str:
        ask_seq["n"] += 1
        result = chain.complete(
            subject_id="omnia-planner",
            prompt=prompt,
        )
        ask_trail.append({
            "ask": ask_seq["n"],
            "status": result.get("status"),
            "served_by": result.get("provider_id", "-"),
            "attempts": [
                f"{a['provider_id']}#{a['attempt']}:{a['status']}"
                for a in result.get("attempts", [])
            ],
        })
        if result.get("status") != "EXECUTED":
            raise RuntimeError(
                f"FALLBACK_EXHAUSTED:{result.get('status')}:"
                f"{';'.join(a.get('error_note', '') for a in result.get('attempts', []))}"
            )
        return _model_text(result)

    planner = GovernedPlanner(ask)
    proposal = planner.propose(goal)
    print("PLANNER_STATUS:", proposal["status"], "ATTEMPTS:", proposal["attempts"])
    print("ASK_TRAIL:", json.dumps(ask_trail, ensure_ascii=False))
    if proposal["status"] != "PLAN_OK" or proposal["plan"] is None:
        print("LAST_ERROR:", proposal["last_error"], file=sys.stderr)
        print("MODEL_RECEIPTS:", rt_model.audit().get("receipt_count"))
        rt.close()
        rt_model.close()
        return 3

    plan = proposal["plan"]
    run_tag = uuid.uuid4().hex[:8]

    def run_step(step):
        rec = rt.execute(
            execution_id=f"plan-{plan.plan_id}-{run_tag}-{step.step_id}",
            subject_id="omnia-plan-executor",
            action_type="PLAN_STEP",
            scope="plan-execution",
            risk_level="LOW",
            executor_kind="SIMULATED",
            arguments={"description": step.description},
        )
        return {
            "status": rec.status,
            "error_note": rec.error_note or "",
            "receipt_digest": rec.receipt_hash,
        }

    executor = PlanExecutor(run_step, allowed_kinds=("SIMULATED",))
    res = executor.execute(plan)

    print("PLAN_ID:", plan.plan_id)
    print("EXECUTOR_STATUS:", res["status"])
    print("EXECUTED:", ",".join(res["executed"]) or "-")
    if res["failed_step"]:
        failed = res["step_results"].get(res["failed_step"], {})
        print(
            "FAILED_STEP:", res["failed_step"],
            "NOTE:", failed.get("status"), "|", failed.get("error_note", ""),
        )
    for label, runtime in (("MAIN", rt), ("MODEL", rt_model)):
        audit = runtime.audit()
        print(
            f"{label}_AUDIT:",
            "CHAIN_VALID:", audit.get("chain_valid"),
            "SIGNATURES_VALID:", audit.get("signatures_valid"),
            "RECEIPTS:", audit.get("receipt_count"),
        )
    rt.close()
    rt_model.close()
    return 0 if res["status"] == "EXECUTED" else 4


if __name__ == "__main__":
    sys.exit(main())
