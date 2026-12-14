from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from omnia_dev_engine.trust_core_v1.universal_data_model import (
    _require_non_empty,
    _require_timestamp,
    canonical_digest,
)


@dataclass(frozen=True)
class DocumentChunk:
    chunk_id: str
    doc_id: str
    source_id: str
    chunk_index: int
    text: str
    ingested_at: str
    scope: str = "PERSONAL_OR_ORG"
    chunk_hash: str = field(init=False)

    def __post_init__(self) -> None:
        _require_non_empty(self.chunk_id, "chunk_id")
        _require_non_empty(self.doc_id, "doc_id")
        _require_non_empty(self.source_id, "source_id")
        if self.chunk_index < 0:
            raise ValueError("chunk_index must be non-negative")
        _require_non_empty(self.text, "text")
        _require_timestamp(self.ingested_at, "ingested_at")
        _require_non_empty(self.scope, "scope")
        payload = {
            "chunk_id": self.chunk_id,
            "doc_id": self.doc_id,
            "source_id": self.source_id,
            "chunk_index": self.chunk_index,
            "text": self.text,
            "ingested_at": self.ingested_at,
            "scope": self.scope,
        }
        object.__setattr__(self, "chunk_hash", canonical_digest(payload))


@dataclass(frozen=True)
class GroundedResponsePackage:
    response_id: str
    query: str
    created_at: str
    internal_document_segments: tuple[dict[str, Any], ...]
    model_reasoning_segments: tuple[dict[str, Any], ...]
    linked_evidence_ids: tuple[str, ...]
    verified: bool = False
    epistemic_state: str = "UNKNOWN"


@dataclass
class PersonalOrgBrain:
    """Additive RAG corpus manager that links evidence and separates document-grounded vs model text."""

    _chunks: dict[str, DocumentChunk] = field(default_factory=dict)
    _evidence_links: dict[str, list[str]] = field(default_factory=dict)

    def ingest_and_chunk(
        self,
        doc_id: str,
        source_id: str,
        raw_text: str,
        ingested_at: str,
        scope: str = "PERSONAL_OR_ORG",
        max_chars: int = 240,
    ) -> list[DocumentChunk]:
        _require_non_empty(doc_id, "doc_id")
        _require_non_empty(source_id, "source_id")
        _require_non_empty(raw_text, "raw_text")
        _require_timestamp(ingested_at, "ingested_at")
        if max_chars < 20:
            raise ValueError("max_chars must be at least 20")

        paragraphs = [p.strip() for p in raw_text.strip().splitlines() if p.strip()]
        chunks: list[DocumentChunk] = []
        idx = 0
        for para in paragraphs:
            for start in range(0, len(para), max_chars):
                segment = para[start : start + max_chars].strip()
                if not segment:
                    continue
                cid = f"{doc_id}-c{idx:03d}"
                chunk = DocumentChunk(
                    chunk_id=cid,
                    doc_id=doc_id.strip(),
                    source_id=source_id.strip(),
                    chunk_index=idx,
                    text=segment,
                    ingested_at=ingested_at,
                    scope=scope.strip(),
                )
                self._chunks[cid] = chunk
                chunks.append(chunk)
                idx += 1
        return chunks

    def link_evidence_to_chunk(self, chunk_id: str, evidence_id: str) -> None:
        _require_non_empty(evidence_id, "evidence_id")
        if chunk_id not in self._chunks:
            raise KeyError(f"Unknown chunk_id: {chunk_id}")
        links = self._evidence_links.setdefault(chunk_id, [])
        if evidence_id.strip() not in links:
            links.append(evidence_id.strip())

    def retrieve(self, keyword: str, limit: int = 5) -> list[DocumentChunk]:
        key = keyword.strip().lower()
        if not key:
            return []
        matched = [c for c in self._chunks.values() if key in c.text.lower() or key in c.doc_id.lower()]
        return matched[: max(0, limit)]

    def compose_grounded_response(
        self,
        response_id: str,
        query: str,
        created_at: str,
        matched_chunks: list[DocumentChunk],
        model_synthesis_notes: list[str],
    ) -> GroundedResponsePackage:
        _require_non_empty(response_id, "response_id")
        _require_non_empty(query, "query")
        _require_timestamp(created_at, "created_at")

        doc_segments: list[dict[str, Any]] = []
        linked_ev: list[str] = []
        for ch in matched_chunks:
            ev_ids = tuple(self._evidence_links.get(ch.chunk_id, ()))
            for eid in ev_ids:
                if eid not in linked_ev:
                    linked_ev.append(eid)
            doc_segments.append(
                {
                    "origin_kind": "INTERNAL_DOCUMENT",
                    "doc_id": ch.doc_id,
                    "source_id": ch.source_id,
                    "chunk_id": ch.chunk_id,
                    "chunk_hash": ch.chunk_hash,
                    "evidence_ids": list(ev_ids),
                    "excerpt": ch.text,
                }
            )

        model_segments: list[dict[str, Any]] = [
            {
                "origin_kind": "MODEL_REASONING_SYNTHESIS",
                "statement": note.strip(),
                "grounded_in_document": False,
            }
            for note in model_synthesis_notes
            if note and note.strip()
        ]

        return GroundedResponsePackage(
            response_id=response_id.strip(),
            query=query.strip(),
            created_at=created_at,
            internal_document_segments=tuple(doc_segments),
            model_reasoning_segments=tuple(model_segments),
            linked_evidence_ids=tuple(linked_ev),
            verified=False,
            epistemic_state="UNKNOWN",
        )
