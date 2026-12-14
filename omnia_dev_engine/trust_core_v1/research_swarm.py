from __future__ import annotations

from dataclasses import dataclass, field

from omnia_dev_engine.trust_core_v1.universal_data_model import (
    _require_non_empty,
    _require_timestamp,
    canonical_digest,
)

ALLOWED_FINDING_VERDICTS: tuple[str, ...] = (
    "UNKNOWN",
    "EVIDENCED_SUPPORT",
    "CONFLICTED",
    "UNSUPPORTED",
)


@dataclass(frozen=True)
class SubQuestion:
    subquestion_id: str
    parent_question_id: str
    prompt: str
    created_at: str

    def __post_init__(self) -> None:
        _require_non_empty(self.subquestion_id, "subquestion_id")
        _require_non_empty(self.parent_question_id, "parent_question_id")
        _require_non_empty(self.prompt, "prompt")
        _require_timestamp(self.created_at, "created_at")


@dataclass(frozen=True)
class SwarmFinding:
    finding_id: str
    subquestion_id: str
    researcher_agent_id: str
    validator_agent_id: str
    summary: str
    recorded_at: str
    source_ids: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    verdict: str = "UNKNOWN"
    provenance_chain_id: str = ""
    finding_hash: str = field(init=False)

    def __post_init__(self) -> None:
        _require_non_empty(self.finding_id, "finding_id")
        _require_non_empty(self.subquestion_id, "subquestion_id")
        _require_non_empty(self.researcher_agent_id, "researcher_agent_id")
        _require_non_empty(self.validator_agent_id, "validator_agent_id")
        if self.researcher_agent_id.strip() == self.validator_agent_id.strip():
            raise ValueError("Researcher and validator agents in swarm must be distinct")
        _require_non_empty(self.summary, "summary")
        _require_timestamp(self.recorded_at, "recorded_at")
        if self.verdict not in ALLOWED_FINDING_VERDICTS:
            raise ValueError(f"Invalid swarm finding verdict: {self.verdict}")
        # Finding with claimed support must retain source & evidence links; otherwise stays UNKNOWN.
        effective_verdict = self.verdict
        if effective_verdict == "EVIDENCED_SUPPORT" and (not self.source_ids or not self.evidence_ids):
            effective_verdict = "UNKNOWN"
        object.__setattr__(self, "verdict", effective_verdict)
        payload = {
            "finding_id": self.finding_id,
            "subquestion_id": self.subquestion_id,
            "researcher_agent_id": self.researcher_agent_id,
            "validator_agent_id": self.validator_agent_id,
            "summary": self.summary,
            "recorded_at": self.recorded_at,
            "source_ids": list(self.source_ids),
            "evidence_ids": list(self.evidence_ids),
            "verdict": effective_verdict,
            "provenance_chain_id": self.provenance_chain_id,
        }
        object.__setattr__(self, "finding_hash", canonical_digest(payload))


@dataclass
class ResearchSwarmCoordinator:
    """Coordinates sub-question decomposition, agent findings, and lineage-preserving fusion."""

    _main_questions: dict[str, str] = field(default_factory=dict)
    _subquestions: dict[str, list[SubQuestion]] = field(default_factory=dict)
    _findings: dict[str, list[SwarmFinding]] = field(default_factory=dict)

    def register_main_question(self, question_id: str, question_text: str) -> None:
        _require_non_empty(question_id, "question_id")
        _require_non_empty(question_text, "question_text")
        self._main_questions[question_id.strip()] = question_text.strip()
        self._subquestions.setdefault(question_id.strip(), [])

    def add_subquestion(self, subq: SubQuestion) -> SubQuestion:
        if subq.parent_question_id not in self._main_questions:
            raise KeyError(f"Unknown parent_question_id: {subq.parent_question_id}")
        self._subquestions[subq.parent_question_id].append(subq)
        self._findings.setdefault(subq.subquestion_id, [])
        return subq

    def record_finding(self, finding: SwarmFinding) -> SwarmFinding:
        if finding.subquestion_id not in self._findings:
            raise KeyError(f"Unknown subquestion_id: {finding.subquestion_id}")
        self._findings[finding.subquestion_id].append(finding)
        return finding

    def fuse_research(self, question_id: str) -> dict[str, object]:
        qid = question_id.strip()
        if qid not in self._main_questions:
            raise KeyError(f"Unknown question_id: {question_id}")
        subqs = self._subquestions.get(qid, [])
        lineage_items: list[dict[str, object]] = []
        for sq in subqs:
            for f in self._findings.get(sq.subquestion_id, ()):
                lineage_items.append(
                    {
                        "subquestion_id": sq.subquestion_id,
                        "finding_id": f.finding_id,
                        "researcher_agent_id": f.researcher_agent_id,
                        "validator_agent_id": f.validator_agent_id,
                        "source_ids": list(f.source_ids),
                        "evidence_ids": list(f.evidence_ids),
                        "provenance_chain_id": f.provenance_chain_id,
                        "verdict": f.verdict,
                        "finding_hash": f.finding_hash,
                    }
                )
        return {
            "question_id": qid,
            "question": self._main_questions[qid],
            "subquestion_count": len(subqs),
            "findings_count": len(lineage_items),
            "lineage": lineage_items,
            "verified": False,
            "epistemic_status": "UNKNOWN_UNLESS_EXTERNALLY_ATTESTED",
        }
