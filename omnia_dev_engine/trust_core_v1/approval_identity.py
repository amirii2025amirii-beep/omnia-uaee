"""Phase 89: ApprovalAuthority — attributable, challenge-response approvals.

Until now the human approval gate was a bare callback returning a string:
"APPROVED" carried no identity, no challenge and no signature — the
receipt only recorded an opaque approval_ref text.  Phase 89 makes the
gate cryptographically attributable:

- ApprovalDecision: a signed, hash-bound decision receipt
  {decision_id, cycle_id, stage, approver_id, method="CHALLENGE_RESPONSE",
  challenge, verdict, proof_alg, proof, requested_at, decided_at} signed
  by the authority; the approver's own proof over the challenge is bound
  INSIDE the decision, so the full evidence chain is independently
  verifiable from the stored JSON alone.
- ApprovalAuthority: two append-only tables in the SAME sqlite ledger
  file: approval_challenges (random tokens, consumed flag — at-most-once
  per challenge) and approval_decisions (full canonical decision JSON
  incl. both proofs and the authority signature, plus a consumed flag —
  at-most-once per decision at gate time).
- Flow: issue_challenge() -> the approver signs the challenge with a
  DEDICATED approval key (separate from receipt keys) -> submit_decision()
  verifies the proof fail-closed (unknown/consumed challenge or bad proof
  refuse) -> the authority countersigns and stores the decision.
- authority.gate(req) is a drop-in approval_gate for SelfEvolutionCycle /
  CompensationCycle: approval_ref MUST be a decision_id; the decision is
  re-verified (hash + authority signature + approver proof), bound to the
  requesting cycle_id/stage, self-approval is refused (approver_id ==
  actor_id), and the decision is consumed on first use.  EVERY violation
  returns "DENIED" — fail-closed, never an exception path that could be
  caught into a permissive default.
"""
from __future__ import annotations

import json
import os
import sqlite3
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner
from omnia_dev_engine.trust_core_v1.universal_data_model import (
    canonical_digest,
)

APPROVAL_VERSION = "omnia-approval-v1"
METHOD_CHALLENGE_RESPONSE = "CHALLENGE_RESPONSE"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS approval_challenges (
    challenge TEXT PRIMARY KEY,
    cycle_id TEXT NOT NULL,
    stage TEXT NOT NULL,
    approver_id TEXT NOT NULL,
    issued_at TEXT NOT NULL,
    consumed INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS approval_decisions (
    decision_id TEXT PRIMARY KEY,
    cycle_id TEXT NOT NULL,
    stage TEXT NOT NULL,
    approver_id TEXT NOT NULL,
    verdict TEXT NOT NULL,
    decision_json TEXT NOT NULL,
    consumed INTEGER NOT NULL DEFAULT 0,
    decided_at TEXT NOT NULL
);
"""


class ApprovalError(Exception):
    """Fail-closed approval violation or constructor misuse."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class ApprovalDecision:
    decision_id: str
    cycle_id: str
    stage: str
    approver_id: str
    method: str
    challenge: str
    verdict: str
    proof_alg: str
    proof: str
    requested_at: str
    decided_at: str
    decision_hash: str = field(init=False)
    signature_alg: str = ""
    signature: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "decision_hash",
                           canonical_digest(_decision_payload(self)))


def _decision_payload(d: ApprovalDecision) -> dict[str, Any]:
    return {
        "decision_id": d.decision_id,
        "cycle_id": d.cycle_id,
        "stage": d.stage,
        "approver_id": d.approver_id,
        "method": d.method,
        "challenge": d.challenge,
        "verdict": d.verdict,
        "proof_alg": d.proof_alg,
        "proof": d.proof,
        "requested_at": d.requested_at,
        "decided_at": d.decided_at,
    }


def _decision_json(d: ApprovalDecision) -> str:
    payload = _decision_payload(d)
    payload.update({
        "decision_hash": d.decision_hash,
        "signature_alg": d.signature_alg,
        "signature": d.signature,
    })
    return json.dumps(payload, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"))


def _decision_from_json(raw: str) -> ApprovalDecision:
    rec = json.loads(raw)
    d = ApprovalDecision(
        decision_id=rec["decision_id"], cycle_id=rec["cycle_id"],
        stage=rec["stage"], approver_id=rec["approver_id"],
        method=rec["method"], challenge=rec["challenge"],
        verdict=rec["verdict"], proof_alg=rec["proof_alg"],
        proof=rec["proof"], requested_at=rec["requested_at"],
        decided_at=rec["decided_at"],
    )
    object.__setattr__(d, "signature_alg", rec.get("signature_alg", ""))
    object.__setattr__(d, "signature", rec.get("signature", ""))
    return d


class ApprovalAuthority:
    """Issues challenges and records countersigned approval decisions."""

    def __init__(self, db_path: str, signer: ReceiptSigner,
                 approver_key: bytes) -> None:
        if not isinstance(db_path, str) or not db_path.strip():
            raise ValueError("db_path must be a non-empty string")
        if not isinstance(signer, ReceiptSigner):
            raise ValueError("signer must be a ReceiptSigner")
        if not isinstance(approver_key, bytes) or len(approver_key) < 16:
            raise ValueError(
                "approver_key must be bytes of at least 16 bytes")
        self._db_path = db_path
        self._signer = signer
        # the approver's DEDICATED key — kept separate from receipt keys
        # in real deployments; every decision submission re-verifies it.
        self._approver_signer = ReceiptSigner(approver_key)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path)
        conn.executescript(_SCHEMA)
        return conn

    # ---- challenge / decision flow -------------------------------------

    def issue_challenge(self, *, cycle_id: str, stage: str,
                        approver_id: str) -> str:
        if not all(isinstance(x, str) and x.strip()
                   for x in (cycle_id, stage, approver_id)):
            raise ValueError("cycle_id, stage, approver_id must be "
                             "non-empty strings")
        challenge = os.urandom(16).hex()
        conn = self._connect()
        try:
            conn.execute(
                "INSERT INTO approval_challenges (challenge, cycle_id, "
                "stage, approver_id, issued_at, consumed) "
                "VALUES (?, ?, ?, ?, ?, 0)",
                (challenge, cycle_id, stage, approver_id, _now()))
            conn.commit()
        finally:
            conn.close()
        return challenge

    def proof_for(self, challenge: str) -> tuple[str, str]:
        """Convenience for the legitimate approver: sign the challenge
        with the dedicated approval key -> (alg, proof_hex)."""
        if not isinstance(challenge, str) or not challenge.strip():
            raise ValueError("challenge must be a non-empty string")
        return self._approver_signer.sign(challenge)

    def submit_decision(self, *, challenge: str, proof_alg: str,
                        proof: str, verdict: str) -> ApprovalDecision:
        """Verify the approver's proof over the challenge, then record a
        countersigned ApprovalDecision.  Fail-closed: unknown or already
        consumed challenge, or invalid proof -> ApprovalError."""
        if not isinstance(challenge, str) or not challenge.strip():
            raise ValueError("challenge must be a non-empty string")
        if verdict not in ("APPROVED", "DENIED"):
            raise ValueError("verdict must be APPROVED or DENIED")
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT cycle_id, stage, approver_id, consumed "
                "FROM approval_challenges WHERE challenge = ?",
                (challenge,)).fetchone()
            if row is None:
                raise ApprovalError("UNKNOWN_CHALLENGE")
            cycle_id, stage, approver_id, consumed = row
            if consumed:
                raise ApprovalError("CHALLENGE_ALREADY_CONSUMED")
            if not self._approver_signer.verify(challenge, proof_alg,
                                                proof):
                raise ApprovalError("PROOF_INVALID")
            decision = ApprovalDecision(
                decision_id=uuid.uuid4().hex,
                cycle_id=cycle_id, stage=stage, approver_id=approver_id,
                method=METHOD_CHALLENGE_RESPONSE, challenge=challenge,
                verdict=verdict, proof_alg=proof_alg, proof=proof,
                requested_at=_now(), decided_at=_now(),
            )
            alg, sig = self._signer.sign(decision.decision_hash)
            object.__setattr__(decision, "signature_alg", alg)
            object.__setattr__(decision, "signature", sig)
            conn.execute(
                "INSERT INTO approval_decisions (decision_id, cycle_id, "
                "stage, approver_id, verdict, decision_json, consumed, "
                "decided_at) VALUES (?, ?, ?, ?, ?, ?, 0, ?)",
                (decision.decision_id, cycle_id, stage, approver_id,
                 verdict, _decision_json(decision), decision.decided_at))
            conn.execute(
                "UPDATE approval_challenges SET consumed = 1 "
                "WHERE challenge = ?", (challenge,))
            conn.commit()
            return decision
        finally:
            conn.close()

    # ---- drop-in gate for cycles ---------------------------------------

    def gate(self, req: dict[str, Any]) -> str:
        """approval_gate callback: approval_ref MUST reference a stored,
        valid, unconsumed APPROVED decision bound to this cycle/stage and
        NOT authored by the requesting actor.  Every violation -> DENIED."""
        try:
            if not isinstance(req, dict):
                return "DENIED"
            ref = req.get("approval_ref")
            cycle_id = req.get("cycle_id")
            stage = req.get("stage")
            actor_id = req.get("actor_id")
            if not all(isinstance(x, str) and x
                       for x in (ref, cycle_id, stage, actor_id)):
                return "DENIED"
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT decision_json, consumed FROM "
                    "approval_decisions WHERE decision_id = ?",
                    (ref,)).fetchone()
            finally:
                conn.close()
            # NOTE: the decision is consumed ONLY on the success path,
            # AFTER every check below passes.  Consuming earlier would let
            # one malformed/bound-to-nothing request burn a legitimate
            # human decision (denial-of-service on approvals).
            if row is None or row[1]:
                return "DENIED"
            d = _decision_from_json(row[0])
            if not self.verify_decision(d)["valid"]:
                return "DENIED"
            if (d.cycle_id != cycle_id or d.stage != stage
                    or d.verdict != "APPROVED"):
                return "DENIED"
            if d.approver_id == actor_id:
                return "DENIED"  # no self-approval
            conn = self._connect()
            try:
                conn.execute(
                    "UPDATE approval_decisions SET consumed = 1 "
                    "WHERE decision_id = ? AND consumed = 0", (ref,))
                conn.commit()
            finally:
                conn.close()
            return "APPROVED"
        except Exception:
            return "DENIED"

    # ---- verification / inspection --------------------------------------

    def verify_decision(self, d: ApprovalDecision) -> dict[str, Any]:
        """Independently re-derive: payload hash, authority signature and
        the approver's proof over the challenge."""
        recomputed = canonical_digest(_decision_payload(d))
        ok_hash = recomputed == d.decision_hash
        ok_sig = bool(self._signer.verify(
            d.decision_hash, d.signature_alg, d.signature))
        ok_proof = bool(self._approver_signer.verify(
            d.challenge, d.proof_alg, d.proof))
        return {"decision_id": d.decision_id, "hash_valid": ok_hash,
                "signature_valid": ok_sig, "proof_valid": ok_proof,
                "valid": ok_hash and ok_sig and ok_proof}

    def decisions(self) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            conn.row_factory = sqlite3.Row
            return [dict(r) for r in conn.execute(
                "SELECT * FROM approval_decisions ORDER BY rowid")]
        finally:
            conn.close()

    def pending_challenges(self) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            conn.row_factory = sqlite3.Row
            return [dict(r) for r in conn.execute(
                "SELECT * FROM approval_challenges "
                "WHERE consumed = 0 ORDER BY rowid")]
        finally:
            conn.close()
