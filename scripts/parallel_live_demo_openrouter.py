#!/usr/bin/env python3
"""Phase 79: LIVE parallel demo — governed wave execution over signed receipts.

Proves the Phase 78 GovernedParallelExecutor against the real OpenRouter API:

  Part A — a LIVE planner ask (through the Phase 74 two-provider fallback
           chain) produces a plan; GovernedParallelExecutor runs it in
           dependency waves with bounded concurrency.
  Part B — a fixed DIAMOND plan (a; b,c || a; d) where every simulated step
           sleeps STEP_SLEEP seconds.  Waves must finish in
           ~3*STEP_SLEEP instead of ~4*STEP_SLEEP (sequential), making the
           parallelism visibly measurable — and threading.Barrier-style
           proof is replaced by a printed wall-time speedup.

Trust properties:
- The API key comes ONLY from OMNIA_OPENROUTER_KEY (fail-closed exit 2).
- Every step execution is a governed execution with its own signed receipt.
  Governed calls are serialized onto ONE dedicated governance thread that
  OWNS the runtime: a sqlite3 connection only accepts calls from its
  creating thread, so the runtime is constructed INSIDE that thread (a
  lock — or even a proxy around a main-thread-built runtime — is NOT
  enough).  The simulated WORK runs outside and truly in parallel.
  Governance is serialized; work is parallel; nothing bypasses receipts.
- Every planner attempt keeps its signed receipt (ASK_TRAIL shows which
  provider served each ask).
- Exit code 0 only when BOTH parts report status EXECUTED.
"""
from __future__ import annotations

import json
import os
import queue
import sys
import threading
import time
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from omnia_dev_engine.trust_core_v1.governed_planner import GovernedPlanner
from omnia_dev_engine.trust_core_v1.model_fallback import GovernedProviderFallbackChain
from omnia_dev_engine.trust_core_v1.model_gateway import GovernedModelGateway
from omnia_dev_engine.trust_core_v1.model_provider import ProviderDescriptor
from omnia_dev_engine.trust_core_v1.parallel_executor import GovernedParallelExecutor
from omnia_dev_engine.trust_core_v1.plan_schema import PlanProposal
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY_ENV = "OMNIA_OPENROUTER_KEY"
ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
PROVIDERS = (
    ("openrouter-nemotron", "nvidia/nemotron-3.5-lightning:free"),
    ("openrouter-llama", "meta-llama/llama-3.3-70b-instruct:free"),
)
_OMNIA_DIR = os.path.join(os.path.expanduser("~"), ".omnia")
DB_PATH = os.path.join(_OMNIA_DIR, "parallel_live_demo.sqlite3")
DB_MODEL_PATH = os.path.join(_OMNIA_DIR, "parallel_live_demo_model.sqlite3")

STEP_SLEEP = 0.35
MAX_WORKERS = 4

DEFAULT_GOAL = (
    "یک پلن چهارمرحله‌ای فقط با گام‌های SIMULATED بساز که در آن حداقل دو گام "
    "موازی باشند (وابستگی نداشته باشند) و یک گام به هر دو وابسته باشد."
)

DIAMOND = {
    "plan_id": "diamond-001",
    "goal": "parallel wave proof",
    "steps": [
        {"step_id": "a", "description": "root", "executor_kind": "SIMULATED",
         "depends_on": []},
        {"step_id": "b", "description": "left branch", "executor_kind": "SIMULATED",
         "depends_on": ["a"]},
        {"step_id": "c", "description": "right branch", "executor_kind": "SIMULATED",
         "depends_on": ["a"]},
        {"step_id": "d", "description": "join", "executor_kind": "SIMULATED",
         "depends_on": ["b", "c"]},
    ],
}


def _model_text(result: dict) -> str:
    out = result.get("output")
    text = out.get("text") if isinstance(out, dict) else None
    if not isinstance(text, str) or not text.strip():
        raise RuntimeError("EMPTY_MODEL_TEXT")
    return text


class GovernanceProxy:
    """Single-writer governance thread that OWNS its GovernedRuntime.

    A sqlite3 connection accepts calls only from the thread that CREATED it,
    so the runtime is constructed INSIDE the governance thread, together
    with all policy/executor configuration (the configure callback).  Any
    thread may then submit execute/audit/close requests over a queue and
    block for the result.  Receipts stay fully governed — merely serialized
    onto one thread.
    """

    def __init__(self, db_path, configure):
        self._db_path = db_path
        self._configure = configure
        self._requests: queue.Queue = queue.Queue()
        self._rt = None
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        self._ready.wait()

    def _loop(self) -> None:
        try:
            rt = GovernedRuntime(db_path=self._db_path)
            self._configure(rt)
        except BaseException as exc:  # init failed: serve the error forever
            self._serve_error(exc)
            return
        self._rt = rt
        self._ready.set()
        while True:
            item = self._requests.get()
            if item is None:
                return
            action, kwargs, out_q = item
            try:
                if action == "execute":
                    out_q.put(("OK", self._rt.execute(**kwargs)))
                elif action == "audit":
                    out_q.put(("OK", self._rt.audit(**kwargs)))
                else:  # close
                    self._rt.close()
                    out_q.put(("OK", None))
            except BaseException as exc:  # never kill the governance thread
                out_q.put(("ERR", exc))

    def _serve_error(self, exc) -> None:
        self._ready.set()
        while True:
            item = self._requests.get()
            if item is None:
                return
            _, _, out_q = item
            out_q.put(("ERR", exc))

    def execute(self, **kwargs):
        out_q: queue.Queue = queue.Queue()
        self._requests.put(("execute", kwargs, out_q))
        kind, payload = out_q.get()
        if kind == "ERR":
            raise payload
        return payload

    def audit(self, **kwargs):
        out_q: queue.Queue = queue.Queue()
        self._requests.put(("audit", kwargs, out_q))
        kind, payload = out_q.get()
        if kind == "ERR":
            raise payload
        return payload

    def close(self) -> None:
        out_q: queue.Queue = queue.Queue()
        self._requests.put(("close", {}, out_q))
        out_q.get()
        self._thread.join(timeout=2)


def _run_part(label: str, plan: PlanProposal, executor, run_step) -> bool:
    print(f"--- {label} ---")
    t0 = time.monotonic()
    res = executor.execute(plan)
    wall = time.monotonic() - t0
    print("STATUS:", res["status"])
    print("WAVES:", json.dumps(res["waves"]))
    print("EXECUTED:", ",".join(res["executed"]) or "-")
    if res["failed_step"]:
        failed = res["step_results"].get(res["failed_step"], {})
        print("FAILED_STEP:", res["failed_step"],
              "NOTE:", failed.get("status"), "|", failed.get("error_note", ""))
    seq_estimate = len(plan.steps) * STEP_SLEEP
    print(f"WALL_TIME: {wall:.2f}s  (sequential estimate: {seq_estimate:.2f}s)")
    return res["status"] == "EXECUTED"


def main() -> int:
    if not os.environ.get(KEY_ENV):
        print("API_KEY_MISSING", file=sys.stderr)
        return 2
    goal = " ".join(sys.argv[1:]).strip() or DEFAULT_GOAL
    os.makedirs(_OMNIA_DIR, exist_ok=True)

    # --- Runtime 1: plan steps, OWNED by the governance thread. ---
    def sim_handler(arguments: dict) -> dict:
        return {
            "status": "SIMULATED_NO_LIVE_EXEC",
            "description": str(arguments.get("description", "")),
        }

    def configure(rt):
        # SIMULATED registered BEFORE anything else.  Policy + executor setup
        # runs inside the governance thread: the sqlite connection (and the
        # persisted policy store) belong to that thread.
        rt.add_rule(PolicyRule(
            rule_id="ALLOW-PLAN-STEP-SIMULATED",
            action_type="PLAN_STEP",
            risk_level="LOW",
            verdict="ALLOW",
            allowed_scopes=("plan-execution",),
            requires_human_approval=False,
        ))
        rt.register_executor("SIMULATED", sim_handler)

    # Single-writer governance thread: the runtime and its sqlite connection
    # are created and used ONLY inside this thread; worker threads reach it
    # exclusively through the queue.  WORK (sleep) stays outside — parallel;
    # governance calls are serialized onto one thread; nothing bypasses
    # receipts.
    proxy = GovernanceProxy(DB_PATH, configure)
    run_tag = uuid.uuid4().hex[:8]

    def run_step(step):
        time.sleep(STEP_SLEEP)  # simulated work — outside governance, parallel
        rec = proxy.execute(
            execution_id=f"par-{run_tag}-{step.step_id}",
            subject_id="omnia-parallel-executor",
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

    executor = GovernedParallelExecutor(run_step, allowed_kinds=("SIMULATED",),
                                        max_workers=MAX_WORKERS)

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
        execution_id_prefix="live-parallel",
    )

    ask_seq = {"n": 0}
    ask_trail: list[dict] = []

    def ask(prompt: str) -> str:
        ask_seq["n"] += 1
        result = chain.complete(subject_id="omnia-planner", prompt=prompt)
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
        proxy.close()
        rt_model.close()
        return 3

    ok_a = _run_part("PART A: LIVE PLAN (parallel waves)", proposal["plan"],
                     executor, run_step)
    diamond = PlanProposal.from_payload(DIAMOND)
    ok_b = _run_part("PART B: DIAMOND PLAN (wave speedup proof)", diamond,
                     executor, run_step)

    main_audit = proxy.audit()
    print(
        "MAIN_AUDIT:",
        "CHAIN_VALID:", main_audit.get("chain_valid"),
        "SIGNATURES_VALID:", main_audit.get("signatures_valid"),
        "RECEIPTS:", main_audit.get("receipt_count"),
    )
    model_audit = rt_model.audit()
    print(
        "MODEL_AUDIT:",
        "CHAIN_VALID:", model_audit.get("chain_valid"),
        "SIGNATURES_VALID:", model_audit.get("signatures_valid"),
        "RECEIPTS:", model_audit.get("receipt_count"),
    )
    proxy.close()
    rt_model.close()
    return 0 if (ok_a and ok_b) else 4


if __name__ == "__main__":
    sys.exit(main())
