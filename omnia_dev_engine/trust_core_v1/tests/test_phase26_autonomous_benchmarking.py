from __future__ import annotations

import unittest

from omnia_dev_engine.trust_core_v1.autonomous_benchmarking import (
    AutonomousBenchmarkRunner,
    BenchmarkRunRecord,
)


class Phase26AutonomousBenchmarkingTests(unittest.TestCase):
    def test_versioned_benchmark_recording_and_delta_report(self) -> None:
        runner = AutonomousBenchmarkRunner()
        r1 = BenchmarkRunRecord(
            run_id="bm-1",
            suite_name="evidence_audit_suite",
            version_tag="v0.1-alpha",
            recorded_at="2026-12-09T21:40:00Z",
            metrics={"negative_test_pass_rate": 0.90, "latency_ms": 18.0},
            evaluator_id="harness-01",
        )
        r2 = BenchmarkRunRecord(
            run_id="bm-2",
            suite_name="evidence_audit_suite",
            version_tag="v0.2-beta",
            recorded_at="2026-12-09T21:50:00Z",
            metrics={"negative_test_pass_rate": 1.00, "latency_ms": 14.5},
            evaluator_id="harness-01",
        )
        runner.record_run(r1)
        runner.record_run(r2)

        cmp = runner.compare_latest_runs("evidence_audit_suite")
        self.assertEqual(cmp["metric_deltas"]["negative_test_pass_rate"]["delta"], 0.1)
        self.assertEqual(cmp["metric_deltas"]["latency_ms"]["delta"], -3.5)
        self.assertFalse(cmp["verified"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
