#!/usr/bin/env python3
"""Phase 73 (fix 2): live end-to-end governed plan demo (P4 milestone).

Two-runtime design (learned from the duplicate-executor crash):
GovernedModelGateway.__init__ registers "SIMULATED" and "HTTP" handlers on
its runtime's broker, and the broker REFUSES duplicate kind registration.
Therefore the planner's model calls run on a SEPARATE governed runtime
(rt_model), while the main runtime (rt) owns the plan-step SIMULATED handler.

Pipeline: goal -> GovernedPlanner (ask over a governed OpenRouter call on
rt_model) -> PlanValidator (inside planner) -> PlanExecutor -> GovernedRuntime
(rt) with a registered SIMULATED plan-step handler.

Trust properties:
- The OpenRouter key comes ONLY from OMNIA_OPENROUTER_KEY (fail-closed exit 2).
- Every planner ask and every plan step is a governed execution with a signed
  receipt appended to a persistent ledger chain (two independent ledgers).
- PlanExecutor is constructed with allowed_kinds=("SIMULATED",) only: even if
  the model proposes HTTP or LOCAL_CMD steps, execution fails closed.
- Exit code 0 only when the whole plan executed under the governed runtime.
"""
from __future__ import annotations

import json
import os
import sys
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from omnia_dev_engine.trust_core_v1.governed_planner import GovernedPlanner
from omnia_dev_engine.trust_core_v1.model_gateway import GovernedModelGateway
from omnia_dev_engine.trust_core_v1.model_provider import ProviderDescriptor
from omnia_dev_engine.trust_core_v1.plan_executor import PlanExecutor
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY_ENV = "OMNIA_OPENROUTER_KEY"
MODEL_ENV = "OMNIA_OPENROUTER_MODEL"
DEFAULT_MODEL = "nvidia/nemotron-3.5-lightning:free"
ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
_OMNIA_DIR = os.path.join(os.path.expanduser("~"), ".omnia")
DB_PATH = os.path.join(_OMNIA_DIR, "plan_live_demo_openrouter.sqlite3")
DB_MODEL_PATH = os.path.join(_OMNIA_DIR, "plan_live_demo_openrouter_model.sqlite3")

DEFAULT_GOAL = (
    "یک پلن سه‌مرحله‌ای فقط با گام‌های SIMULATED بساز که ترتیب وابستگی "
    "گام‌ها را برای آماده‌سازی یک گزارش ساده نشان می‌دهد."
)


def _model_text(result: dict) -> str:
    if result.get("status") != "EXECUTED":
        raise RuntimeError(
            f"MODEL_CALL_{result.get('status')}:{result.get('error_note') or ''}"
        )
    out = result.get("output")
    text = out.get("text") if isinstance(out, dict) else None
    if not isinstance(text, str) or not text.strip():
        raise RuntimeError("EMPTY_MODEL_TEXT")
    return text


def main() -> int:
    if not os.environ.get(KEY_ENV):
        print("API_KEY_MISSING", file=sys.stderr)
        return 2
    model = os.environ.get(MODEL_ENV, DEFAULT_MODEL).strip() or DEFAULT_MODEL
    goal = " ".join(sys.argv[1:]).strip() or DEFAULT_GOAL

    os.makedirs(_OMNIA_DIR, exist_ok=True)

    # --- Runtime 1: plan steps. The SIMULATED handler is registered BEFORE
    # anything else can claim that kind on this broker. ---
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
        # Deterministic, side-effect-free plan-step handler.
        return {
            "status": "SIMULATED_NO_LIVE_EXEC",
            "description": str(arguments.get("description", "")),
        }

    rt.register_executor("SIMULATED", sim_handler)

    # --- Runtime 2: planner model calls. The gateway owns SIMULATED+HTTP
    # handlers on THIS broker; we never register executors here ourselves. ---
    rt_model = GovernedRuntime(db_path=DB_MODEL_PATH)
    gw_model = GovernedModelGateway(runtime=rt_model)
    gw_model.register_provider(
        ProviderDescriptor(
            provider_id="openrouter",
            kind="HTTP_JSON",
            model=model,
            endpoint=ENDPOINT,
            api_key_env=KEY_ENV,
        ),
        allow=True,
    )

    ask_seq = {"n": 0}

    def ask(prompt: str) -> str:
        ask_seq["n"] += 1
        result = gw_model.complete(
            execution_id=f"plan-ask-{ask_seq['n']}-{uuid.uuid4().hex[:12]}",
            subject_id="omnia-planner",
            provider_id="openrouter",
            prompt=prompt,
        )
        return _model_text(result)

    planner = GovernedPlanner(ask)
    proposal = planner.propose(goal)
    print("PLANNER_STATUS:", proposal["status"], "ATTEMPTS:", proposal["attempts"])
    if proposal["status"] != "PLAN_OK" or proposal["plan"] is None:
        print("LAST_ERROR:", proposal["last_error"], file=sys.stderr)
        print(
            "REPORT:",
            json.dumps(proposal.get("report") or {}, ensure_ascii=False)[:400],
            file=sys.stderr,
        )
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
