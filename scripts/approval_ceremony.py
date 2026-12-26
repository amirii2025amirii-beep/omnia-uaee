#!/usr/bin/env python3
"""Phase 94C: live positive-approval ceremony (one run, three acts).

Act 1 LOCK      GovernedRuntime + REVIEW policy -> the first execute is
                BLOCKED_BY_GATE: nothing runs without a human.
Act 2 CHALLENGE ApprovalAuthority issues a 128-bit random challenge.
                The human decides (APPROVE / DENY / DECLINE) and, for
                APPROVE or DENY, signs the challenge in a SECOND terminal:
                    python3 scripts/approval_sign.py <challenge>
                then pastes "<alg>:<proof_hex>" back here.
Act 3 VERDICT   APPROVED: self-approval is refused live (the decision is
                NOT burned), the real gate returns APPROVED, the runtime
                unlocks and the second execute is EXECUTED.
                DENIED: the second execute stays BLOCKED_BY_GATE.
Fail-closed: every deviation ends in an explicit *_BLOCKED result; the
runtime can only be unlocked by a verified, unconsumed, no-self-approval
human decision countersigned by the authority.
"""
from __future__ import annotations

import os
import re
import shutil
import sys
import tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, ".."))

from omnia_dev_engine.trust_core_v1.approval_identity import (
    ApprovalAuthority,
    ApprovalError,
)
from omnia_dev_engine.trust_core_v1.policy_engine import PolicyRule
from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

CEREMONY_VERSION = "omnia-approval-ceremony-v1"
CYCLE_ID = "ceremony-94c"
STAGE = "dispatch"
APPROVER_ID = "human-operator"
ACTOR_ID = "agent-1"
EXECUTION_ID = "ceremony-94c-exec-1"
DEFAULT_KEY_PATH = os.path.join(
    os.path.expanduser("~"), ".omnia", "approval_key")
_PROOF_RE = re.compile(
    r"^([A-Za-z0-9._+\-/=]+):([A-Za-z0-9._+\-/=]+)$")


class CeremonyError(Exception):
    """Environment problem -> fail-closed abort with an explicit code."""


def _approver_key(path: str) -> bytes:
    """Load the DEDICATED approval key (never the receipt signing key).

    Loading must byte-match scripts/approval_sign.py so the proof the
    human signs in the second terminal verifies here.  The key content is
    never printed.
    """
    if not os.path.isfile(path):
        print("APPROVAL_KEY_MISSING:", path)
        print("create it (content stays secret):")
        print("  mkdir -p ~/.omnia")
        print("  head -c 32 /dev/urandom > ~/.omnia/approval_key")
        print("  chmod 600 ~/.omnia/approval_key")
        raise CeremonyError("APPROVAL_KEY_MISSING")
    mode = os.stat(path).st_mode & 0o777
    if mode != 0o600:
        print("APPROVAL_KEY_BAD_MODE:", oct(mode), "-> chmod 600", path)
        raise CeremonyError("APPROVAL_KEY_BAD_MODE")
    with open(path, "rb") as fh:
        key = fh.read().strip()
    if len(key) < 16:
        raise CeremonyError("APPROVAL_KEY_TOO_SHORT")
    return key


def _tmp_base() -> str:
    # Termux /tmp is unreliable; keep ceremony scratch under ~/.omnia/tmp.
    base = os.path.join(os.path.expanduser("~"), ".omnia", "tmp")
    os.makedirs(base, exist_ok=True)
    return base


def _act1_lock(runtime_key: bytes) -> GovernedRuntime:
    rt = GovernedRuntime(signing_key=runtime_key)
    rt.add_rule(PolicyRule(
        rule_id="REVIEW-94C", action_type="SENSITIVE_ACTION",
        risk_level="HIGH", verdict="REVIEW", allowed_scopes=(),
        requires_human_approval=True,
        description="ceremony: sensitive action needs human approval"))
    rt.register_executor("SIMULATED", lambda args: {"ok": True})
    rec = _execute_once(rt)
    if rec.status != "BLOCKED_BY_GATE":
        raise CeremonyError("ACT1_EXPECTED_BLOCKED")
    print("ACT1_LOCK_OK: first execute blocked by gate (status=%s)"
          % rec.status)
    return rt


def _execute_once(rt: GovernedRuntime):
    return rt.execute(
        execution_id=EXECUTION_ID, subject_id=ACTOR_ID,
        action_type="SENSITIVE_ACTION", scope="sensitive",
        risk_level="HIGH", executor_kind="SIMULATED", arguments={"x": 1})


def _act2(authority: ApprovalAuthority, ask):
    word = (ask("decision? (APPROVE / DENY / DECLINE): ")
            or "").strip().upper()
    if word == "DECLINE":
        return None
    if word not in ("APPROVE", "DENY"):
        raise CeremonyError("ACT2_UNKNOWN_DECISION")
    challenge = authority.issue_challenge(
        cycle_id=CYCLE_ID, stage=STAGE, approver_id=APPROVER_ID)
    print("CHALLENGE:", challenge)
    print("second terminal:")
    print("  python3 scripts/approval_sign.py", challenge)
    answer = (ask("paste <alg>:<proof_hex> for challenge %s: "
                  % challenge) or "").strip()
    m = _PROOF_RE.match(answer)
    if not m:
        raise CeremonyError("ACT2_MALFORMED_PROOF")
    return word, challenge, m.group(1), m.group(2)


def _act3_approved(rt: GovernedRuntime, authority: ApprovalAuthority,
                   decision) -> dict:
    verdict = authority.verify_decision(decision)
    if not verdict["valid"]:
        raise CeremonyError("ACT3_DECISION_VERIFY_FAILED")
    print("ACT3_DECISION_VERIFIED:", decision.decision_id)
    self_gate = authority.gate({
        "approval_ref": decision.decision_id, "cycle_id": CYCLE_ID,
        "stage": STAGE, "actor_id": APPROVER_ID})
    if self_gate != "DENIED":
        raise CeremonyError("ACT3_SELF_APPROVAL_NOT_REFUSED")
    print("ACT3_SELF_APPROVAL_REFUSED_OK (decision preserved)")
    gate = authority.gate({
        "approval_ref": decision.decision_id, "cycle_id": CYCLE_ID,
        "stage": STAGE, "actor_id": ACTOR_ID})
    if gate != "APPROVED":
        raise CeremonyError("ACT3_GATE_DENIED")
    print("ACT3_GATE_APPROVED_OK")
    rt.approve(EXECUTION_ID, approver_id=APPROVER_ID,
               note="94C decision " + decision.decision_id)
    rec = _execute_once(rt)
    if rec.status != "EXECUTED":
        raise CeremonyError("ACT3_SECOND_EXECUTE_NOT_EXECUTED")
    print("ACT3_EXECUTE_OK: second execute status=%s" % rec.status)
    return {"status": "APPROVED_EXECUTED", "decision_id":
            decision.decision_id, "self_approval_refused": True}


def _act3_denied(rt: GovernedRuntime, authority: ApprovalAuthority,
                 decision) -> dict:
    gate = authority.gate({
        "approval_ref": decision.decision_id, "cycle_id": CYCLE_ID,
        "stage": STAGE, "actor_id": ACTOR_ID})
    if gate != "DENIED":
        raise CeremonyError("ACT3_DENY_GATE_NOT_DENIED")
    print("ACT3_DENY_GATE_OK: human denial denies the gate")
    rec = _execute_once(rt)
    if rec.status != "BLOCKED_BY_GATE":
        raise CeremonyError("ACT3_DENY_EXECUTE_RAN")
    print("ACT3_DENY_EXECUTE_OK: second execute status=%s" % rec.status)
    return {"status": "DENIED_BLOCKED", "decision_id":
            decision.decision_id, "self_approval_refused": False}


def _finish_blocked(rt: GovernedRuntime, code: str) -> dict:
    rec = _execute_once(rt)
    if rec.status != "BLOCKED_BY_GATE":
        raise CeremonyError("FAILCLOSED_VIOLATION")
    print("CEREMONY_94C_%s_BLOCKED" % code)
    return {"status": code + "_BLOCKED", "decision_id": "",
            "self_approval_refused": False}


def run_ceremony(*, ask=input, key_path: str | None = None) -> dict:
    key_path = (key_path or os.environ.get("OMNIA_APPROVAL_KEY", "")
                or DEFAULT_KEY_PATH)
    print("== OMNIA approval ceremony ==", CEREMONY_VERSION)
    approver_key = _approver_key(key_path)
    # One-shot ceremony: nothing is persisted beyond this process, so an
    # ephemeral runtime key is enough; the approver key is the durable one.
    runtime_key = os.urandom(32)
    tmp = tempfile.mkdtemp(prefix="omnia94c-", dir=_tmp_base())
    try:
        rt = _act1_lock(runtime_key)
        authority = ApprovalAuthority(
            os.path.join(tmp, "authority.sqlite3"),
            ReceiptSigner(runtime_key), approver_key)
        try:
            act2 = _act2(authority, ask)
            if act2 is None:
                return _finish_blocked(rt, "DECLINED")
            word, challenge, alg, proof = act2
            try:
                decision = authority.submit_decision(
                    challenge=challenge, proof_alg=alg, proof=proof,
                    verdict="APPROVED" if word == "APPROVE" else "DENIED")
            except ApprovalError as exc:
                print("PROOF_REJECTED_BY_AUTHORITY:", exc)
                return _finish_blocked(rt, "PROOF_INVALID")
            if word == "APPROVE":
                return _act3_approved(rt, authority, decision)
            return _act3_denied(rt, authority, decision)
        except CeremonyError as exc:
            return _finish_blocked(rt, str(exc.args[0]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    try:
        result = run_ceremony()
    except CeremonyError as exc:
        print("CEREMONY_94C_ABORTED:", exc.args[0])
        return 2
    print("CEREMONY_RESULT:", result["status"])
    return 0 if result["status"] == "APPROVED_EXECUTED" else 1


if __name__ == "__main__":
    sys.exit(main())
