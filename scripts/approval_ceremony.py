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


def _act2(authority: ApprovalAuthority, ask,
          decision: str | None = None):
    if decision is None:
        raw = (ask("decision? [1=APPROVE 2=DENY 3=DECLINE]: ")
               or "").strip().upper()
        raw = raw.translate(str.maketrans(
            "\u06f0\u06f1\u06f2\u06f3\u06f4\u06f5\u06f6\u06f7\u06f8\u06f9"
            "\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669",
            "01234567890123456789"))
        word = {"1": "APPROVE", "APPROVE": "APPROVE",
                "2": "DENY", "DENY": "DENY",
                "3": "DECLINE", "DECLINE": "DECLINE"}.get(raw, "")
    else:
        word = decision.strip().upper()
    if word == "DECLINE":
        return None
    if word not in ("APPROVE", "DENY"):
        raise CeremonyError("ACT2_UNKNOWN_DECISION")
    challenge = authority.issue_challenge(
        cycle_id=CYCLE_ID, stage=STAGE, approver_id=APPROVER_ID)
    print("CHALLENGE:", challenge)
    print("second terminal:")
    print("  python3 scripts/approval_sign.py", challenge)
    for attempt in range(3):
        answer = (ask("paste <alg>:<proof_hex> for challenge %s: "
                      % challenge) or "").strip()
        if answer.upper() == "DECLINE":
            return None
        m = _PROOF_RE.match(answer)
        if m:
            return word, challenge, m.group(1), m.group(2)
        print("MALFORMED_PROOF, try %d of 3" % (attempt + 1))
    raise CeremonyError("ACT2_MALFORMED_PROOF")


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


def _ceremony_db() -> str:
    return os.path.join(_tmp_base(), "ceremony-94c-authority.sqlite3")


def _proof_file() -> str:
    return os.path.join(_tmp_base(), "last_proof.txt")


def _start_ceremony(decision: str) -> dict:
    db = _ceremony_db()
    if os.path.exists(db):
        os.remove(db)
    approver_key = _approver_key(
        os.environ.get("OMNIA_APPROVAL_KEY", "") or DEFAULT_KEY_PATH)
    runtime_key = os.urandom(32)
    _act1_lock(runtime_key)
    authority = ApprovalAuthority(
        db, ReceiptSigner(runtime_key), approver_key)
    challenge = authority.issue_challenge(
        cycle_id=CYCLE_ID, stage=STAGE, approver_id=APPROVER_ID)
    pf = _proof_file()
    print("CHALLENGE:", challenge)
    print("STEP 2 - run in the SECOND terminal:")
    print("  python3 scripts/approval_sign.py", challenge, ">", pf)
    print("STEP 3 - then run HERE:")
    print("  python3 scripts/approval_ceremony.py",
          "--" + decision.lower(), "--proof-file", pf)
    return {"status": "CHALLENGE_PENDING", "decision_id": "",
            "self_approval_refused": False}


def _finish_ceremony(decision: str, proof_path: str) -> dict:
    db = _ceremony_db()
    if not os.path.isfile(db):
        raise CeremonyError("NO_PENDING_CEREMONY")
    if not os.path.isfile(proof_path):
        raise CeremonyError("PROOF_FILE_MISSING")
    approver_key = _approver_key(
        os.environ.get("OMNIA_APPROVAL_KEY", "") or DEFAULT_KEY_PATH)
    runtime_key = os.urandom(32)
    rt = _act1_lock(runtime_key)
    authority = ApprovalAuthority(
        db, ReceiptSigner(runtime_key), approver_key)
    pend = authority.pending_challenges()
    if not pend:
        raise CeremonyError("NO_PENDING_CHALLENGE")
    challenge = pend[-1]["challenge"]
    with open(proof_path, "r") as fh:
        answer = fh.read().strip()
    m = _PROOF_RE.match(answer)
    if not m:
        raise CeremonyError("PROOF_FILE_MALFORMED")
    verdict = "APPROVED" if decision == "APPROVE" else "DENIED"
    try:
        d = authority.submit_decision(
            challenge=challenge, proof_alg=m.group(1), proof=m.group(2),
            verdict=verdict)
    except ApprovalError as exc:
        print("PROOF_REJECTED_BY_AUTHORITY:", exc)
        return _finish_blocked(rt, "PROOF_INVALID")
    if decision == "APPROVE":
        return _act3_approved(rt, authority, d)
    return _act3_denied(rt, authority, d)


def run_ceremony(*, ask=input, key_path: str | None = None,
                 decision: str | None = None) -> dict:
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
            act2 = _act2(authority, ask, decision)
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
    argv = sys.argv[1:]
    decision = None
    if "--approve" in argv:
        decision = "APPROVE"
    elif "--deny" in argv:
        decision = "DENY"
    if decision is None:
        print("usage: approval_ceremony.py --approve|--deny "
              "[--proof-file PATH]")
        return 2
    try:
        if "--proof-file" in argv:
            result = _finish_ceremony(
                decision, argv[argv.index("--proof-file") + 1])
        else:
            result = _start_ceremony(decision)
    except CeremonyError as exc:
        print("CEREMONY_94C_ABORTED:", exc.args[0])
        return 2
    print("CEREMONY_RESULT:", result["status"])
    return 0 if result["status"] in ("APPROVED_EXECUTED",
                                    "CHALLENGE_PENDING") else 1


if __name__ == "__main__":
    sys.exit(main())
