#!/usr/bin/env python3
"""Phase 86: LIVE self-evolution demo — one full governed cycle with OpenRouter.

Runs the Phase 83 pipeline END TO END with real components:
  DISCOVER -> PROPOSE -> GOVERNED_PLAN -> EXECUTE -> EVALUATE -> ATTEST
  -> POST_DEPLOYMENT_AUDIT

- DISCOVER/PROPOSE/GOVERNED_PLAN ask a live OpenRouter model (free tier)
  through the governed fallback chain; every ask leaves a signed receipt
  on the model ledger.
- EXECUTE goes through the shared GovernanceProxy (single-writer governed
  runtime): every plan step is a governed, signed execution receipt.
  Steps are strictly SIMULATED — the model can NEVER trigger a real effect.
- Human approval gate (Phase 89, attributable): before EXECUTE the script
  issues a signed challenge; you approve from a SECOND terminal session via
  scripts/approval_sign.py with the dedicated approval key, then paste the
  alg:proof line. The countersigned ApprovalDecision is stored append-only
  and consumed at-most-once; empty/invalid proof DENIES and halts.
- ATTEST uses the real Phase 80 IndependentAttestator over the proxy
  ledger (out-of-band, read-only). POST_DEPLOYMENT_AUDIT consumes the
  attestation REPORT — never the executor's own claim.
- GOVERNED_PLAN fails closed: model output must parse as JSON and every
  step must be executor_kind "SIMULATED", else the cycle HALTS with a
  signed FAIL receipt.

Usage:
  python3 scripts/self_evolution_live_demo_openrouter.py            # live
  python3 scripts/self_evolution_live_demo_openrouter.py --dry-run  # canned model
"""
from __future__ import annotations

import json
import os
import sys
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from omnia_dev_engine.trust_core_v1.evolution_memory import (
    OUTCOME_COMPLETED,
    OUTCOME_HALTED,
    EvolutionMemory,
)
from omnia_dev_engine.trust_core_v1.approval_identity import (
    ApprovalAuthority,
    ApprovalError,
)
from omnia_dev_engine.trust_core_v1.governance_proxy import GovernanceProxy
from omnia_dev_engine.trust_core_v1.independent_attestator import (
    IndependentAttestator,
)
from omnia_dev_engine.trust_core_v1.model_fallback import (
    GovernedProviderFallbackChain,
)
from omnia_dev_engine.trust_core_v1.model_gateway import GovernedModelGateway
from omnia_dev_engine.trust_core_v1.model_provider import ProviderDescriptor
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.receipt_signing import (
    DEFAULT_KEY_PATH,
    ReceiptSigner,
)
from omnia_dev_engine.trust_core_v1.self_evolution import SelfEvolutionCycle
from omnia_dev_engine.trust_core_v1.self_evolution_runner import (
    SelfEvolutionRunner,
)
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY_ENV = "OMNIA_OPENROUTER_KEY"
ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
PROVIDERS = (
    ("openrouter-nemotron", "nvidia/nemotron-3.5-lightning:free"),
    ("openrouter-gemma", "google/gemma-4-31b-it:free"),
)
_OMNIA_DIR = os.path.join(os.path.expanduser("~"), ".omnia")
DB_PATH = os.path.join(_OMNIA_DIR, "self_evolution_live_demo.sqlite3")
DB_MODEL_PATH = os.path.join(_OMNIA_DIR, "self_evolution_live_demo_model.sqlite3")
DB_APPROVAL_PATH = os.path.join(_OMNIA_DIR, "approval_decisions.sqlite3")
APPROVAL_KEY_PATH = os.path.join(_OMNIA_DIR, "approval_key")
APPROVER_ID = "human-operator"

DISCOVER_PROMPT = (
    "You are the DISCOVERY agent of OMNIA, a trust-governance system. "
    "Name exactly ONE low-risk improvement area for such a system. "
    "Answer with ONE short line, no lists, no markdown."
)
PROPOSE_PROMPT = (
    "You are the PROPOSAL agent of OMNIA. Based on this discovery signal: "
    "{signal}\n"
    "Propose exactly one SIMULATED (no real-world effect) improvement step. "
    'Answer with strict JSON only: {{"proposal": "...", "risk": "LOW"}}'
)
PLAN_PROMPT = (
    "You are the PLANNING agent of OMNIA. Turn this proposal into a plan of "
    "1 to 3 steps. Every step MUST use executor_kind \"SIMULATED\". "
    "Proposal: {proposal}\n"
    'Answer with strict JSON only: {{"plan_id": "se-001", "steps": '
    '[{{"step_id": "s1", "description": "...", "executor_kind": "SIMULATED", '
    '"depends_on": []}}]}}'
)


def _extract_json(text: str) -> dict:
    """Best-effort strict JSON extraction from a model answer."""
    t = text.strip()
    if t.startswith("```"):
        t = t.strip("`")
        if t.startswith("json"):
            t = t[4:]
    start, end = t.find("{"), t.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("MODEL_JSON_NOT_FOUND")
    obj = json.loads(t[start:end + 1])
    if not isinstance(obj, dict):
        raise ValueError("MODEL_JSON_NOT_OBJECT")
    return obj


def _configure(rt) -> None:
    rt.add_rule(PolicyRule(
        rule_id="ALLOW-PLAN-STEP-SIMULATED",
        action_type="PLAN_STEP",
        risk_level="LOW",
        verdict="ALLOW",
        allowed_scopes=("plan-execution",),
        requires_human_approval=False,
    ))
    rt.register_executor("SIMULATED", lambda args: {
        "status": "SIMULATED_NO_LIVE_EXEC",
        "description": str(args.get("description", "")),
    })


def _validate_plan(plan: dict) -> None:
    steps = plan.get("steps")
    if not isinstance(steps, list) or not 1 <= len(steps) <= 3:
        raise ValueError("PLAN_STEPS_OUT_OF_RANGE")
    for s in steps:
        if not isinstance(s, dict) or not str(s.get("step_id", "")).strip():
            raise ValueError("PLAN_STEP_INVALID")
        if str(s.get("executor_kind", "")).upper() != "SIMULATED":
            raise ValueError("PLAN_STEP_NOT_SIMULATED")


def _canned_ask(prompt: str) -> str:
    if "DISCOVERY" in prompt:
        return "coverage of replanner fallback paths"
    if "PROPOSAL" in prompt:
        return json.dumps({"proposal": "add a replanner regression probe",
                           "risk": "LOW"})
    return json.dumps({"plan_id": "se-001", "steps": [
        {"step_id": "s1", "description": "probe replanner fallback",
         "executor_kind": "SIMULATED", "depends_on": []},
        {"step_id": "s2", "description": "record coverage delta",
         "executor_kind": "SIMULATED", "depends_on": ["s1"]},
    ]})


def _live_ask(rt_model) -> object:
    gw_model = GovernedModelGateway(runtime=rt_model)
    for provider_id, model in PROVIDERS:
        gw_model.register_provider(ProviderDescriptor(
            provider_id=provider_id, kind="HTTP_JSON", model=model,
            endpoint=ENDPOINT, api_key_env=KEY_ENV), allow=True)
    chain = GovernedProviderFallbackChain(
        gw_model, tuple(pid for pid, _ in PROVIDERS),
        max_attempts_per_provider=1, backoff_seconds=1.0,
        execution_id_prefix="se-live")

    def ask(prompt: str) -> str:
        result = chain.complete(subject_id="omnia-model-agent", prompt=prompt)
        if result.get("status") != "EXECUTED":
            raise RuntimeError(
                f"MODEL_ASK_FAILED:{result.get('status')}:"
                + ";".join(a.get("error_note", "")
                           for a in result.get("attempts", [])))
        out = result.get("output")
        text = out.get("text") if isinstance(out, dict) else None
        if not isinstance(text, str) or not text.strip():
            raise RuntimeError("EMPTY_MODEL_TEXT")
        return text
    return ask


def main() -> int:
    dry = "--dry-run" in sys.argv[1:]
    if not dry and not os.environ.get(KEY_ENV):
        print("API_KEY_MISSING (or use --dry-run)", file=sys.stderr)
        return 2

    os.makedirs(_OMNIA_DIR, exist_ok=True)
    tag = uuid.uuid4().hex[:8]
    cycle_id = f"se-live-{tag}"
    print(f"CYCLE_ID: {cycle_id}  MODE: {'DRY-RUN' if dry else 'LIVE'}")

    # ONE explicit signing key shared by proxy, model runtime, cycle and
    # attestator.  GovernedRuntime(signing_key=None) generates a RANDOM key,
    # so we pass the audited default key file explicitly (Phase 82 audit).
    ReceiptSigner()  # ensure the default key file exists (auto-create, 600)
    SIGNING_KEY = DEFAULT_KEY_PATH.read_bytes().strip()
    signer = ReceiptSigner(SIGNING_KEY)

    # Phase 89: attributable approval — a DEDICATED approver key (never the
    # receipt key) plus an append-only, at-most-once decision ledger.
    if not os.path.exists(APPROVAL_KEY_PATH):
        fd = os.open(APPROVAL_KEY_PATH,
                     os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(os.urandom(32))
    os.chmod(APPROVAL_KEY_PATH, 0o600)
    with open(APPROVAL_KEY_PATH, "rb") as f:
        approver_key = f.read().strip()
    authority = ApprovalAuthority(DB_APPROVAL_PATH, signer, approver_key)

    # Phase 90: evolution memory — every cycle outcome and every
    # lesson is a signed, hash-chained entry; tampering is
    # detectable fail-closed via verify_chain().
    memory = EvolutionMemory(
        os.path.join(_OMNIA_DIR, "evolution_memory.sqlite3"),
        signer)

    # main governed runtime behind the shared single-writer proxy
    proxy = GovernanceProxy(DB_PATH, _configure, signing_key=SIGNING_KEY)
    # model ledger (separate receipts for every model ask)
    rt_model = GovernedRuntime(db_path=DB_MODEL_PATH, signing_key=SIGNING_KEY)

    ask = _canned_ask if dry else _live_ask(rt_model)

    def human_approval(req: dict) -> str:
        print("\n=== HUMAN APPROVAL GATE (challenge-response) ===")
        print(json.dumps(req, ensure_ascii=False, indent=2)[:600])
        ch = authority.issue_challenge(
            cycle_id=req["cycle_id"], stage=req["stage"],
            approver_id=APPROVER_ID)
        print("CHALLENGE:", ch)
        print("Approve IN A SECOND TERMUX SESSION with the dedicated key:")
        print(f"  python3 scripts/approval_sign.py {ch}")
        line = input(
            "Paste its output (alg:proof) — ENTER alone DENIES: ").strip()
        if not line:
            print("NO_PROOF -> DENIED")
            return "DENIED"
        alg, _, proof = line.partition(":")
        try:
            dec = authority.submit_decision(
                challenge=ch, proof_alg=alg.strip(), proof=proof.strip(),
                verdict="APPROVED")
        except ApprovalError as exc:
            print("DECISION_REFUSED:", exc)
            return "DENIED"
        print("DECISION_ID:", dec.decision_id)
        # the REAL gate path: re-verifies hash + authority signature +
        # approver proof, checks binding, consumes at-most-once
        return authority.gate({
            "cycle_id": req["cycle_id"], "stage": req["stage"],
            "actor_id": req["actor_id"],
            "approval_ref": dec.decision_id})

    def h_discover(_prev):
        signal = ask(DISCOVER_PROMPT).strip().splitlines()[0][:200]
        return {"signals": [signal]}

    def h_propose(prev):
        obj = _extract_json(ask(PROPOSE_PROMPT.format(
            signal=prev["signals"][0])))
        if str(obj.get("risk", "")).upper() != "LOW":
            raise ValueError("PROPOSAL_RISK_NOT_LOW")
        return {"proposal": str(obj["proposal"])[:300], "risk": "LOW"}

    def h_plan(prev):
        plan = _extract_json(ask(PLAN_PROMPT.format(
            proposal=prev["proposal"])))
        _validate_plan(plan)
        return plan

    def h_execute(prev):
        executed = []
        for s in prev["steps"]:
            rec = proxy.execute(
                execution_id=f"se-{tag}-{s['step_id']}",
                subject_id="self-evolution", action_type="PLAN_STEP",
                scope="plan-execution", risk_level="LOW",
                executor_kind="SIMULATED",
                arguments={"description": str(s.get("description", ""))},
            )
            executed.append({"execution_id": rec.execution_id,
                             "status": rec.status,
                             "receipt_hash": rec.receipt_hash})
            if rec.status != "EXECUTED":
                raise RuntimeError(f"STEP_NOT_EXECUTED:{rec.execution_id}")
        return {"executed": executed}

    def h_evaluate(prev):
        ok = all(e["status"] == "EXECUTED" for e in prev["executed"])
        if not ok:
            raise RuntimeError("EVALUATION_FAILED")
        return {"verdict": "PASS",
                "checks": ["all-steps-executed", "receipts-signed"]}

    def h_audit(prev):
        return {"audit": "post-deployment-independent",
                "attestation_report": prev,
                "based_on_executor_claim": False}

    handlers = {"DISCOVER": h_discover, "PROPOSE": h_propose,
                "GOVERNED_PLAN": h_plan, "EXECUTE": h_execute,
                "EVALUATE": h_evaluate, "POST_DEPLOYMENT_AUDIT": h_audit}

    cycle = SelfEvolutionCycle(cycle_id=cycle_id, signer=signer,
                               code_version="v0.5-p86",
                               approval_gate=human_approval)
    attestator = IndependentAttestator(DB_PATH, ReceiptSigner(SIGNING_KEY))
    runner = SelfEvolutionRunner(cycle=cycle, handlers=handlers,
                                 attestator=attestator,
                                 approval_ref=f"LIVE-HR-{tag}")

    res = runner.run()
    print("\n=== CYCLE RESULT ===")
    print(json.dumps({k: v for k, v in res.items() if k != "stage_results"},
                     ensure_ascii=False, indent=2))
    for stage, sr in res.get("stage_results", {}).items():
        dig = sr["output_digest"][:16]
        print(f"  {stage}: digest={dig}...")

    main_audit = proxy.audit()
    model_audit = rt_model.audit()
    snap_verdict = None
    if res["status"] == "COMPLETED":
        from omnia_dev_engine.trust_core_v1.self_evolution import (
            verify_snapshot,
        )
        snap_verdict = verify_snapshot(cycle.snapshot(), signer)
    print("MAIN_AUDIT:", json.dumps(main_audit))
    print("MODEL_AUDIT:", json.dumps(model_audit))
    print("CHAIN_REVERIFY:", json.dumps(snap_verdict))
    proxy.close()
    rt_model.close()
    ok = (res["status"] == "COMPLETED" and main_audit["chain_valid"]
          and main_audit["signatures_valid"]
          and model_audit["chain_valid"]
          and bool(snap_verdict and snap_verdict["chain_valid"]))
    print("RESULT:", "SELF_EVOLUTION_LIVE_OK" if ok else "SELF_EVOLUTION_HALTED")
    stage_digests = {stage: sr["output_digest"] for stage, sr in
                     res.get("stage_results", {}).items()}
    # Phase 90: record this cycle outcome in signed evolution
    # memory; recording never flips the cycle verdict, failures
    # print loudly (MEMORY_RECORD_FAIL) and the run continues.
    try:
        memory.record_cycle(
            cycle_id, "DRY-RUN" if dry else "LIVE",
            OUTCOME_COMPLETED if res["status"] == "COMPLETED"
            else OUTCOME_HALTED,
            transition_count=int(res.get("transition_count", 0)),
            failed_stage=str(res.get("failed_stage", "")),
            fail_reason=str(res.get("fail_reason", "")),
            stage_digests=stage_digests,
            receipt_count=int(main_audit.get("receipt_count", 0)),
            chain_valid=bool(main_audit.get("chain_valid", False)))
        print("MEMORY_RECORDED:", cycle_id)
        if len(memory.cycles()) == 1:
            memory.record_lesson(
                cycle_id, "OBSERVATION",
                "meta-llama/llama-3.3-70b-instruct:free was delisted"
                " from OpenRouter (verified live); PROVIDERS swapped"
                " to google/gemma-4-31b-it:free")
            memory.record_lesson(
                cycle_id, "OBSERVATION",
                "nvidia/nemotron-3.5-lightning:free is a reasoning"
                " model; allocate max_tokens>=400 or content arrives"
                " null")
            print("MEMORY_SEED_LESSONS: 2")
    except Exception as exc:
        print("MEMORY_RECORD_FAIL:", exc)
    return 0 if ok else 4


if __name__ == "__main__":
    sys.exit(main())
