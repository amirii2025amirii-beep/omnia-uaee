"""OMNIA Phase 92 — Frontier R&D Directorate.

Governed research and development: ideas arrive from models, but the
Directorate never lets an idea upgrade itself.  Four pillars:

- ArchitectureResearchLedger: append-only, hash-chained, signed ledger
  of research proposals and their verdicts.  Every proposal is born
  UNSUBSTANTIATED; upgrading to SUBSTANTIATED REQUIRES receipt
  references (real, auditable evidence); REJECTED requires a written
  note.  verify_chain() re-computes every hash, checks prev-linkage
  and signatures fail-closed — same guarantees as EvolutionMemory.
- EvaluationComparator: declares a winner only when BOTH sides carry
  a non-empty output_digest and a numeric score; ties are reported as
  ties, never resolved silently.
- ResearchDiscoveryStage (Phase 92 part 2): governed model asks for
  research proposals, parsed fail-closed (same bounded-retry loop as
  GovernedPlanner); recorded UNSUBSTANTIATED, always.
- ComputeDispatchPlanner (Phase 92 part 2): turns approved proposals
  into GOVERNED_PLAN-compatible steps; executor_kind REMOTE is never
  a default — it requires an explicit policy opt-in.

Design principle: research may DREAM, but only receipts may PROMOTE.
"""
from __future__ import annotations

import json
import os
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable

from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner
from omnia_dev_engine.trust_core_v1.universal_data_model import (
    canonical_digest,
)

FRONTIER_DIRECTOR_VERSION = "omnia-frontier-director-v1"

ENTRY_PROPOSAL = "PROPOSAL"
ENTRY_VERDICT = "VERDICT"

VERDICT_UNSUBSTANTIATED = "UNSUBSTANTIATED"
VERDICT_SUBSTANTIATED = "SUBSTANTIATED"
VERDICT_REJECTED = "REJECTED"

_VERDICTS = (VERDICT_UNSUBSTANTIATED, VERDICT_SUBSTANTIATED,
              VERDICT_REJECTED)

GENESIS = "0" * 64


class FrontierDirectorError(Exception):
    """Fail-closed violation of the frontier-director contract."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class FrontierEntry:
    """One signed, hash-chained ledger entry (proposal or verdict)."""
    entry_id: str
    entry_type: str       # PROPOSAL or VERDICT
    proposal_id: str      # owning proposal (== subject for PROPOSAL)
    data: dict[str, Any]
    prev_hash: str
    entry_hash: str
    signature_alg: str
    signature: str
    recorded_at: str

    def payload(self) -> dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "entry_type": self.entry_type,
            "proposal_id": self.proposal_id,
            "data": self.data,
            "prev_hash": self.prev_hash,
            "recorded_at": self.recorded_at,
        }

    def compute_hash(self) -> str:
        return canonical_digest(self.payload())


class ArchitectureResearchLedger:
    """Append-only, signed, hash-chained ledger of research proposals."""

    def __init__(self, db_path: str, signer: ReceiptSigner) -> None:
        if not isinstance(db_path, str) or not db_path.strip():
            raise ValueError("db_path must be a non-empty string")
        if not isinstance(signer, ReceiptSigner):
            raise ValueError("signer must be a ReceiptSigner")
        self._signer = signer
        parent = os.path.dirname(os.path.abspath(db_path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        self._db = sqlite3.connect(db_path)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS fd_entries ("
            "seq INTEGER PRIMARY KEY AUTOINCREMENT,"
            "entry_id TEXT UNIQUE NOT NULL,"
            "entry_type TEXT NOT NULL,"
            "proposal_id TEXT NOT NULL,"
            "payload_json TEXT NOT NULL,"
            "prev_hash TEXT NOT NULL,"
            "entry_hash TEXT UNIQUE NOT NULL,"
            "signature_alg TEXT NOT NULL,"
            "signature TEXT NOT NULL,"
            "recorded_at TEXT NOT NULL)")
        self._db.commit()

    # ---- append (the ONLY write path) -------------------------------------

    def _append(self, entry_type: str, proposal_id: str,
                data: dict[str, Any]) -> FrontierEntry:
        prev = self._last_hash()
        entry_id = uuid.uuid4().hex
        rec_at = _now()
        staged = FrontierEntry(
            entry_id=entry_id, entry_type=entry_type,
            proposal_id=proposal_id, data=data, prev_hash=prev,
            entry_hash="", signature_alg="", signature="",
            recorded_at=rec_at)
        h = staged.compute_hash()
        alg, sig = self._signer.sign(h)
        self._db.execute(
            "INSERT INTO fd_entries (entry_id, entry_type, proposal_id,"
            " payload_json, prev_hash, entry_hash, signature_alg,"
            " signature, recorded_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (entry_id, entry_type, proposal_id,
             json.dumps(data, sort_keys=True, ensure_ascii=False,
                        separators=(",", ":")),
             prev, h, alg, sig, rec_at))
        self._db.commit()
        return FrontierEntry(
            entry_id=entry_id, entry_type=entry_type,
            proposal_id=proposal_id, data=data, prev_hash=prev,
            entry_hash=h, signature_alg=alg, signature=sig,
            recorded_at=rec_at)

    def _last_hash(self) -> str:
        row = self._db.execute(
            "SELECT entry_hash FROM fd_entries"
            " ORDER BY seq DESC LIMIT 1").fetchone()
        return row[0] if row else GENESIS

    # ---- proposals ---------------------------------------------------------

    def record_proposal(self, proposal_id: str, title: str,
                        hypothesis: str, source: str = "",
                        origin_cycle_id: str = "",
                        rationale: str = "") -> FrontierEntry:
        if not isinstance(proposal_id, str) or not proposal_id.strip():
            raise FrontierDirectorError("PROPOSAL_ID_INVALID")
        if not isinstance(title, str) or not title.strip():
            raise FrontierDirectorError("TITLE_EMPTY")
        if not isinstance(hypothesis, str) or not hypothesis.strip():
            raise FrontierDirectorError("HYPOTHESIS_EMPTY")
        if self._proposal_exists(proposal_id):
            raise FrontierDirectorError("PROPOSAL_ALREADY_RECORDED")
        # EVERY proposal is born UNSUBSTANTIATED — no exceptions.
        data = {"title": title, "hypothesis": hypothesis,
                "source": str(source or ""),
                "origin_cycle_id": str(origin_cycle_id or ""),
                "rationale": str(rationale or ""),
                "verdict": VERDICT_UNSUBSTANTIATED, "evidence": [],
                "note": ""}
        return self._append(ENTRY_PROPOSAL, proposal_id, data)

    def update_verdict(self, proposal_id: str, verdict: str,
                       evidence_receipt_refs: list[str] | None = None,
                       note: str = "") -> FrontierEntry:
        if not self._proposal_exists(proposal_id):
            raise FrontierDirectorError("UNKNOWN_PROPOSAL")
        if verdict not in _VERDICTS:
            raise FrontierDirectorError("VERDICT_INVALID")
        current = self.latest_verdict(proposal_id)
        if current["verdict"] == verdict:
            raise FrontierDirectorError("VERDICT_UNCHANGED")
        refs = list(evidence_receipt_refs or [])
        if not all(isinstance(r, str) and r.strip() for r in refs):
            raise FrontierDirectorError("EVIDENCE_INVALID")
        if verdict == VERDICT_SUBSTANTIATED and not refs:
            raise FrontierDirectorError("EVIDENCE_REQUIRED")
        if verdict == VERDICT_REJECTED and not str(note or "").strip():
            raise FrontierDirectorError("REJECTION_REQUIRES_NOTE")
        data = {"verdict": verdict, "evidence": refs,
                "note": str(note or "")}
        return self._append(ENTRY_VERDICT, proposal_id, data)

    def _proposal_exists(self, proposal_id: str) -> bool:
        row = self._db.execute(
            "SELECT 1 FROM fd_entries WHERE entry_type = ?"
            " AND proposal_id = ? LIMIT 1",
            (ENTRY_PROPOSAL, proposal_id)).fetchone()
        return row is not None

    # ---- verification ------------------------------------------------------

    def verify_chain(self) -> dict[str, Any]:
        rows = self._db.execute(
            "SELECT entry_id, entry_type, proposal_id, payload_json,"
            " prev_hash, entry_hash, signature_alg, signature,"
            " recorded_at FROM fd_entries ORDER BY seq").fetchall()
        prev = GENESIS
        for i, (eid, etype, pid, pj, ph, h, alg, sig, rat) in enumerate(
                rows):
            staged = FrontierEntry(
                entry_id=eid, entry_type=etype, proposal_id=pid,
                data=json.loads(pj), prev_hash=ph, entry_hash=h,
                signature_alg=alg, signature=sig, recorded_at=rat)
            if staged.compute_hash() != h:
                return {"valid": False, "entries": len(rows),
                        "broken_at": i, "reason": "HASH_MISMATCH"}
            if ph != prev:
                return {"valid": False, "entries": len(rows),
                        "broken_at": i, "reason": "CHAIN_BREAK"}
            if not self._signer.verify(h, alg, sig):
                return {"valid": False, "entries": len(rows),
                        "broken_at": i, "reason": "SIGNATURE_INVALID"}
            prev = h
        return {"valid": True, "entries": len(rows), "broken_at": None,
                "reason": None}

    # ---- queries (read-only) ----------------------------------------------

    def _rows_to_dicts(self, rows: list) -> list[dict[str, Any]]:
        out = []
        for (eid, etype, pid, pj, ph, h, alg, sig, rat) in rows:
            out.append({"entry_id": eid, "entry_type": etype,
                        "proposal_id": pid, "data": json.loads(pj),
                        "prev_hash": ph, "entry_hash": h,
                        "signature_alg": alg, "signature": sig,
                        "recorded_at": rat})
        return out

    _SELECT = ("SELECT entry_id, entry_type, proposal_id, payload_json,"
               " prev_hash, entry_hash, signature_alg, signature,"
               " recorded_at FROM fd_entries")

    def proposals(self) -> list[dict[str, Any]]:
        rows = self._db.execute(
            self._SELECT + " WHERE entry_type = ?"
            " ORDER BY seq", (ENTRY_PROPOSAL,)).fetchall()
        return self._rows_to_dicts(rows)

    def verdicts(self, proposal_id: str = "") -> list[dict[str, Any]]:
        q = self._SELECT + " WHERE entry_type = ?"
        args: list = [ENTRY_VERDICT]
        if proposal_id:
            q += " AND proposal_id = ?"
            args.append(proposal_id)
        q += " ORDER BY seq"
        rows = self._db.execute(q, args).fetchall()
        return self._rows_to_dicts(rows)

    def latest_verdict(self, proposal_id: str) -> dict[str, Any]:
        if not self._proposal_exists(proposal_id):
            raise FrontierDirectorError("UNKNOWN_PROPOSAL")
        row = self._db.execute(
            self._SELECT + " WHERE entry_type = ? AND proposal_id = ?"
            " ORDER BY seq DESC LIMIT 1",
            (ENTRY_VERDICT, proposal_id)).fetchone()
        if row is None:
            # proposal exists but no explicit verdict yet: birth verdict
            prow = self._db.execute(
                self._SELECT + " WHERE entry_type = ?"
                " AND proposal_id = ? ORDER BY seq LIMIT 1",
                (ENTRY_PROPOSAL, proposal_id)).fetchone()
            d = json.loads(prow[3])
            return {"verdict": d["verdict"], "evidence": [],
                    "note": "", "entry_hash": prow[5]}
        d = json.loads(row[3])
        return {"verdict": d["verdict"], "evidence": list(d["evidence"]),
                "note": d.get("note", ""), "entry_hash": row[5]}

    def stats(self) -> dict[str, int]:
        props = self.proposals()
        by_verdict = {v: 0 for v in _VERDICTS}
        for p in props:
            pid = p["proposal_id"]
            rows = self._db.execute(
                "SELECT payload_json FROM fd_entries WHERE entry_type = ?"
                " AND proposal_id = ? ORDER BY seq DESC LIMIT 1",
                (ENTRY_VERDICT, pid)).fetchall()
            verdict = (json.loads(rows[0][0])["verdict"] if rows
                       else p["data"]["verdict"])
            by_verdict[verdict] += 1
        updates = len(self.verdicts())
        return {"proposals": len(props),
                "unsubstantiated": by_verdict[VERDICT_UNSUBSTANTIATED],
                "substantiated": by_verdict[VERDICT_SUBSTANTIATED],
                "rejected": by_verdict[VERDICT_REJECTED],
                "verdict_updates": updates}


class EvaluationComparator:
    """Fail-closed comparison of two evaluation runs.

    A winner exists ONLY if both sides carry a non-empty string
    output_digest, distinct labels, and numeric scores.  A tie is
    reported as a tie — never silently resolved.
    """

    def compare(self, eval_a: dict[str, Any],
                eval_b: dict[str, Any]) -> dict[str, Any]:
        side_a = self._check("A", eval_a)
        side_b = self._check("B", eval_b)
        if side_a["label"] == side_b["label"]:
            raise FrontierDirectorError("LABELS_MUST_DIFFER")
        diff = side_a["score"] - side_b["score"]
        if diff == 0:
            winner = None
        elif diff > 0:
            winner = side_a["label"]
        else:
            winner = side_b["label"]
        return {"winner": winner, "margin": abs(diff),
                "a": side_a, "b": side_b,
                "tie": winner is None}

    def _check(self, side: str, ev: Any) -> dict[str, Any]:
        if not isinstance(ev, dict):
            raise FrontierDirectorError(f"EVAL_{side}_NOT_DICT")
        label = ev.get("label")
        digest = ev.get("output_digest")
        score = ev.get("score")
        if not isinstance(label, str) or not label.strip():
            raise FrontierDirectorError(f"EVAL_{side}_LABEL_REQUIRED")
        if not isinstance(digest, str) or not digest.strip():
            raise FrontierDirectorError(f"EVAL_{side}_DIGEST_REQUIRED")
        if isinstance(score, bool) or not isinstance(score, (int, float)):
            raise FrontierDirectorError(f"EVAL_{side}_SCORE_INVALID")
        return {"label": label, "output_digest": digest,
                "score": float(score)}


# ===========================================================================
# Pillar 3: ResearchDiscoveryStage — governed model asks, fail-closed parse,
# every accepted idea recorded UNSUBSTANTIATED in the ledger.
# ===========================================================================

AskFn = Callable[[str], dict[str, Any]]

DISCOVERY_PROMPT_TEMPLATE = """You are the research-discovery stage of \
OMNIA's Frontier R&D Directorate. Propose up to {max_proposals} \
CONCRETE, testable architecture research ideas for the system below.

Context (recent lessons learned — respect them):
{lessons}

Respond with ONLY a JSON object (no prose, no markdown) of this exact shape:
{{"proposals": [{{"proposal_id": "rp-...", "title": "...", \
"hypothesis": "...", "rationale": "..."}}]}}

Rules:
- proposal_id must be unique short ids (rp-1, rp-2, ...).
- hypothesis must be falsifiable and testable by a simulated evaluation.
- Maximum {max_proposals} proposals.
- No destructive operations, no credential handling, no network calls.

GOAL: {goal}
"""

CORRECTION_TEMPLATE = """Your previous proposal batch was rejected by the \
deterministic validator: {report}
Respond again with ONLY a corrected JSON object in the same shape.
"""


def _extract_json(text: str) -> dict[str, Any]:
    """Fail-closed JSON extraction: fenced block, then outermost braces."""
    if not isinstance(text, str):
        raise ValueError("MODEL_OUTPUT_NOT_TEXT")
    candidate = text.strip()
    if "```" in candidate:
        parts = candidate.split("```")
        for part in parts:
            trimmed = part.strip()
            if trimmed.startswith("json"):
                trimmed = trimmed[4:].strip()
            if trimmed.startswith("{"):
                candidate = trimmed
                break
    start = candidate.find("{")
    end = candidate.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("NO_JSON_OBJECT_FOUND")
    obj = json.loads(candidate[start:end + 1])
    if not isinstance(obj, dict):
        raise ValueError("JSON_NOT_OBJECT")
    return obj


class ResearchDiscoveryStage:
    """Governed discovery: ask -> validate fail-closed -> record cold.

    The model can only ever ADD entries to the ledger, and every entry
    it adds is born UNSUBSTANTIATED.  Promotion is impossible from here.
    """

    def __init__(self, chain: Any, ledger: ArchitectureResearchLedger, *,
                 subject_id: str = "frontier-discovery",
                 max_proposals: int = 5,
                 max_attempts: int = 3,
                 lessons_provider: Callable[[], list[str]] | None = None
                 ) -> None:
        complete = getattr(chain, "complete", None)
        if not callable(complete):
            raise ValueError("CHAIN_MUST_PROVIDE_COMPLETE")
        if not isinstance(ledger, ArchitectureResearchLedger):
            raise ValueError("LEDGER_MUST_BE_RESEARCH_LEDGER")
        if not isinstance(subject_id, str) or not subject_id.strip():
            raise ValueError("SUBJECT_ID_REQUIRED")
        if int(max_proposals) < 1:
            raise ValueError("MAX_PROPOSALS_TOO_LOW")
        if int(max_attempts) < 1:
            raise ValueError("MAX_ATTEMPTS_TOO_LOW")
        self._complete = complete
        self._ledger = ledger
        self._subject_id = subject_id
        self._max_proposals = int(max_proposals)
        self._max_attempts = int(max_attempts)
        self._lessons_provider = lessons_provider

    def build_prompt(self, goal: str) -> str:
        lessons = ""
        if self._lessons_provider is not None:
            try:
                items = list(self._lessons_provider()) or []
            except Exception as exc:  # memory must not crash discovery
                items = []
                lessons = f"(memory unavailable: {type(exc).__name__})"
            if items:
                lessons = "\n".join(f"- {t}" for t in items)
        else:
            lessons = "(none recorded yet)"
        return DISCOVERY_PROMPT_TEMPLATE.format(
            max_proposals=self._max_proposals, lessons=lessons,
            goal=goal)

    def discover(self, goal: str) -> dict[str, Any]:
        prompt = self.build_prompt(goal)
        feedback = ""
        last_error = ""
        report: dict[str, Any] | None = None
        for _attempt in range(self._max_attempts):
            res = self._complete(subject_id=self._subject_id,
                                 prompt=prompt + feedback)
            if not isinstance(res, dict):
                last_error = "CHAIN_RESULT_NOT_DICT"
                break
            if res.get("status") != "EXECUTED":
                return {"status": "FAILED",
                        "reason": "ALL_PROVIDERS_FAILED",
                        "attempts": res.get("attempts", []),
                        "recorded": []}
            raw = res.get("output")
            try:
                obj = _extract_json(raw)
                proposals = self._validate(obj)
            except (ValueError, json.JSONDecodeError,
                    FrontierDirectorError) as exc:
                last_error = f"PARSE_FAILED:{exc}"
                feedback = CORRECTION_TEMPLATE.format(
                    report=json.dumps({"error": str(exc)},
                                      ensure_ascii=False))
                continue
            recorded = []
            for p in proposals:
                entry = self._ledger.record_proposal(
                    p["proposal_id"], p["title"], p["hypothesis"],
                    source=f"model:{res.get('provider_id', '?')}",
                    rationale=p.get("rationale", ""))
                recorded.append({"proposal_id": p["proposal_id"],
                                 "entry_id": entry.entry_id,
                                 "verdict": VERDICT_UNSUBSTANTIATED})
            return {"status": "RECORDED", "reason": "",
                    "provider_id": res.get("provider_id", ""),
                    "output_digest": res.get("output_digest", ""),
                    "recorded": recorded}
        return {"status": "FAILED", "reason": last_error or "EXHAUSTED",
                "recorded": [], "report": report}

    def _validate(self, obj: dict[str, Any]) -> list[dict[str, Any]]:
        raw = obj.get("proposals")
        if not isinstance(raw, list) or not raw:
            raise FrontierDirectorError("NO_PROPOSALS")
        if len(raw) > self._max_proposals:
            raise FrontierDirectorError("TOO_MANY_PROPOSALS")
        seen: set[str] = set()
        out: list[dict[str, Any]] = []
        for p in raw:
            if not isinstance(p, dict):
                raise FrontierDirectorError("PROPOSAL_NOT_DICT")
            pid = p.get("proposal_id")
            title = p.get("title")
            hyp = p.get("hypothesis")
            if (not isinstance(pid, str) or not pid.strip()
                    or not isinstance(title, str) or not title.strip()
                    or not isinstance(hyp, str) or not hyp.strip()):
                raise FrontierDirectorError("PROPOSAL_FIELDS_INVALID")
            if pid in seen:
                raise FrontierDirectorError("DUPLICATE_PROPOSAL_ID")
            seen.add(pid)
            out.append({"proposal_id": pid, "title": title,
                        "hypothesis": hyp,
                        "rationale": str(p.get("rationale", ""))})
        return out


# ===========================================================================
# Pillar 4: ComputeDispatchPlanner — turn SUBSTANTIATED proposals into
# GOVERNED_PLAN-compatible step lists.  Deterministic, fail-closed:
# - only SUBSTANTIATED proposals get plans (NOT_SUBSTANTIATED otherwise)
# - executor kinds must be in the constructor-provided allowlist
#   (device callers pass execution_broker.ALLOWED_EXECUTOR_KINDS);
#   the DEFAULT allowlist is ("SIMULATED",) — the most conservative.
# - every non-SIMULATED kind REQUIRES an explicit policy object with
#   verdict "REVIEW" and requires_human_approval=True (POLICY_GATE_REQUIRED
#   otherwise).  Nothing escalates by default, ever.
# ===========================================================================

DISPATCH_TEMPLATES: dict[str, tuple[tuple[str, str], ...]] = {
    # kind -> (description template, risk note)
    "SIMULATED": (
        "Simulated evaluation of hypothesis for proposal {pid}",
        "strictly simulated; no real effect"),
    "EVALUATION": (
        "Comparative evaluation run against baseline for {pid}",
        "evaluation harness; digests compared by EvaluationComparator"),
    "EVIDENCE": (
        "Record evaluation receipt references as evidence for {pid}",
        "append-only ledger evidence update"),
}


class ComputeDispatchPlanner:
    """Proposal -> governed plan steps.  Default-deny beyond SIMULATED."""

    def __init__(self, ledger: ArchitectureResearchLedger, *,
                 allowed_kinds: tuple[str, ...] = ("SIMULATED",),
                 max_steps: int = 8) -> None:
        if not isinstance(ledger, ArchitectureResearchLedger):
            raise ValueError("LEDGER_MUST_BE_RESEARCH_LEDGER")
        kinds = tuple(str(k) for k in allowed_kinds)
        if not kinds or any(not k.strip() for k in kinds):
            raise ValueError("ALLOWED_KINDS_REQUIRED")
        if "SIMULATED" not in kinds:
            raise ValueError("SIMULATED_MUST_BE_ALLOWED")
        if int(max_steps) < 1:
            raise ValueError("MAX_STEPS_TOO_LOW")
        self._ledger = ledger
        self._kinds = kinds
        self._max_steps = int(max_steps)

    def plan_for(self, proposal_id: str, *, policy: Any = None
                 ) -> dict[str, Any]:
        verdict_info = self._ledger.latest_verdict(proposal_id)
        if verdict_info["verdict"] != VERDICT_SUBSTANTIATED:
            raise FrontierDirectorError("NOT_SUBSTANTIATED")
        steps: list[dict[str, Any]] = []
        prev_step = ""
        for kind in ("SIMULATED", "EVALUATION", "EVIDENCE"):
            if kind not in self._kinds or kind not in DISPATCH_TEMPLATES:
                continue
            if kind != "SIMULATED":
                self._require_policy(kind, policy)
            if len(steps) >= self._max_steps:
                break
            desc, note = DISPATCH_TEMPLATES[kind]
            sid = f"s{len(steps) + 1}"
            steps.append({"step_id": sid, "executor_kind": kind,
                          "description": desc.format(pid=proposal_id)
                          + f" ({note})",
                          "depends_on": [prev_step] if prev_step else []})
            prev_step = sid
        if not steps:
            raise FrontierDirectorError("NO_DISPATCHABLE_STEPS")
        return {"plan_id": f"dispatch-{proposal_id}",
                "goal": f"Substantiate proposal {proposal_id}",
                "created_at": _now(),
                "steps": steps,
                "requires_human_approval": any(
                    s["executor_kind"] != "SIMULATED" for s in steps),
                "evidence": list(verdict_info["evidence"])}

    def _require_policy(self, kind: str, policy: Any) -> None:
        if policy is None:
            raise FrontierDirectorError(
                f"POLICY_GATE_REQUIRED:{kind}")
        verdict = getattr(policy, "verdict", None)
        approval = getattr(policy, "requires_human_approval", None)
        rule_id = getattr(policy, "rule_id", None)
        action_type = getattr(policy, "action_type", None)
        if (not isinstance(rule_id, str) or not rule_id.strip()
                or not isinstance(action_type, str)
                or not action_type.strip()):
            raise FrontierDirectorError(f"POLICY_INVALID:{kind}")
        if verdict != "REVIEW" or approval is not True:
            raise FrontierDirectorError(
                f"POLICY_GATE_REQUIRED:{kind}")
