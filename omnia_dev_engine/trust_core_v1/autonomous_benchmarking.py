from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from omnia_dev_engine.trust_core_v1.universal_data_model import (
    _require_non_empty,
    _require_timestamp,
    canonical_digest,
)


@dataclass(frozen=True)
class BenchmarkRunRecord:
    run_id: str
    suite_name: str
    version_tag: str
    recorded_at: str
    metrics: dict[str, float]
    evaluator_id: str
    notes: str = ""
    run_hash: str = field(init=False)

    def __post_init__(self) -> None:
        _require_non_empty(self.run_id, "run_id")
        _require_non_empty(self.suite_name, "suite_name")
        _require_non_empty(self.version_tag, "version_tag")
        _require_timestamp(self.recorded_at, "recorded_at")
        _require_non_empty(self.evaluator_id, "evaluator_id")
        if not self.metrics:
            raise ValueError("BenchmarkRunRecord requires at least one metric")
        clean_metrics: dict[str, float] = {}
        for k, v in self.metrics.items():
            _require_non_empty(str(k), "metric_name")
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                raise ValueError(f"Metric value for {k} must be numeric")
            clean_metrics[str(k).strip()] = float(v)
        object.__setattr__(self, "metrics", clean_metrics)
        payload = {
            "run_id": self.run_id,
            "suite_name": self.suite_name,
            "version_tag": self.version_tag,
            "recorded_at": self.recorded_at,
            "metrics": self.metrics,
            "evaluator_id": self.evaluator_id,
            "notes": self.notes,
        }
        object.__setattr__(self, "run_hash", canonical_digest(payload))


@dataclass
class AutonomousBenchmarkRunner:
    """Records versioned evaluation runs and computes transparent performance deltas."""

    _runs: dict[str, list[BenchmarkRunRecord]] = field(default_factory=dict)

    def record_run(self, record: BenchmarkRunRecord) -> BenchmarkRunRecord:
        runs = self._runs.setdefault(record.suite_name.strip(), [])
        if any(existing.run_id == record.run_id for existing in runs):
            raise ValueError(f"Duplicate benchmark run_id: {record.run_id}")
        runs.append(record)
        return record

    def runs_for_suite(self, suite_name: str) -> tuple[BenchmarkRunRecord, ...]:
        return tuple(self._runs.get(suite_name.strip(), ()))

    def compare_latest_runs(self, suite_name: str) -> dict[str, Any]:
        runs = self._runs.get(suite_name.strip(), [])
        if len(runs) < 2:
            raise ValueError(f"At least 2 benchmark runs are required to compare suite: {suite_name}")
        prev_run = runs[-2]
        curr_run = runs[-1]
        all_keys = sorted(set(prev_run.metrics.keys()) | set(curr_run.metrics.keys()))
        deltas: dict[str, dict[str, float | None]] = {}
        for key in all_keys:
            prev_val = prev_run.metrics.get(key)
            curr_val = curr_run.metrics.get(key)
            delta = round(curr_val - prev_val, 6) if (prev_val is not None and curr_val is not None) else None
            deltas[key] = {
                "previous": prev_val,
                "current": curr_val,
                "delta": delta,
            }
        return {
            "suite_name": suite_name.strip(),
            "previous_run": {"run_id": prev_run.run_id, "version_tag": prev_run.version_tag},
            "current_run": {"run_id": curr_run.run_id, "version_tag": curr_run.version_tag},
            "metric_deltas": deltas,
            "verified": False,
        }
