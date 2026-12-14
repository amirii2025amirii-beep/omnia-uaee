from __future__ import annotations

from dataclasses import dataclass, field

from omnia_dev_engine.trust_core_v1.universal_data_model import Source, _require_non_empty, _require_timestamp


@dataclass(frozen=True)
class SourceRevisionRecord:
    source_id: str
    version: str
    recorded_at: str
    content_hash: str
    status: str
    provenance_id: str | None = None
    note: str = ""

    def __post_init__(self) -> None:
        _require_non_empty(self.source_id, "source_id")
        _require_non_empty(self.version, "version")
        _require_timestamp(self.recorded_at, "recorded_at")
        _require_non_empty(self.content_hash, "content_hash")
        _require_non_empty(self.status, "status")


@dataclass
class SourceRegistry:
    """Additive registry for external/internal sources, content digests, and revision history."""

    _sources: dict[str, Source] = field(default_factory=dict)
    _history: dict[str, list[SourceRevisionRecord]] = field(default_factory=dict)

    def register_source(self, source: Source, note: str = "SOURCE_INGESTED") -> Source:
        if source.source_id in self._sources:
            raise ValueError(f"Source already registered: {source.source_id}")
        self._sources[source.source_id] = source
        self._history[source.source_id] = [
            SourceRevisionRecord(
                source_id=source.source_id,
                version=source.version,
                recorded_at=source.acquired_at,
                content_hash=source.content_hash,
                status=source.status,
                provenance_id=source.provenance_id,
                note=note,
            )
        ]
        return source

    def record_revision(
        self,
        source_id: str,
        version: str,
        recorded_at: str,
        content_hash: str,
        status: str = "OBSERVED",
        provenance_id: str | None = None,
        note: str = "SOURCE_UPDATED",
    ) -> Source:
        _require_non_empty(version, "version")
        _require_timestamp(recorded_at, "recorded_at")
        _require_non_empty(content_hash, "content_hash")
        _require_non_empty(status, "status")
        current = self.get_source(source_id)
        updated = Source(
            source_id=current.source_id,
            source_type=current.source_type,
            locator=current.locator,
            acquired_at=current.acquired_at,
            content_hash=content_hash.strip(),
            schema_version=current.schema_version,
            version=version.strip(),
            status=status.strip(),
            provenance_id=provenance_id if provenance_id is not None else current.provenance_id,
            metadata={**current.metadata, "last_revision_at": recorded_at},
        )
        self._sources[source_id] = updated
        self._history.setdefault(source_id, []).append(
            SourceRevisionRecord(
                source_id=source_id,
                version=updated.version,
                recorded_at=recorded_at,
                content_hash=updated.content_hash,
                status=updated.status,
                provenance_id=updated.provenance_id,
                note=note,
            )
        )
        return updated

    def get_source(self, source_id: str) -> Source:
        if source_id not in self._sources:
            raise KeyError(f"Unknown source_id: {source_id}")
        return self._sources[source_id]

    def history(self, source_id: str) -> tuple[SourceRevisionRecord, ...]:
        if source_id not in self._history:
            raise KeyError(f"Unknown source_id: {source_id}")
        return tuple(self._history[source_id])

    def find_by_digest(self, content_hash: str) -> tuple[Source, ...]:
        needle = content_hash.strip()
        return tuple(s for s in self._sources.values() if s.content_hash == needle)
