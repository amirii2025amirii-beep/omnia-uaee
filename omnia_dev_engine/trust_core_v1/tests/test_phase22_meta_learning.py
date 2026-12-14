from __future__ import annotations

import unittest

from omnia_dev_engine.trust_core_v1.knowledge_graph import EvaluationFeedbackRecord
from omnia_dev_engine.trust_core_v1.meta_learning_loop import MetaLearningLoop


class Phase22MetaLearningLoopTests(unittest.TestCase):
    def test_meta_learning_uses_valid_feedback_and_blocks_consensus_feedback(self) -> None:
        ts = "2026-12-09T21:00:00Z"
        loop = MetaLearningLoop()

        fb_good_a = EvaluationFeedbackRecord("fb-1", "model-alpha", "cl-1", ts, "INDEPENDENT_EVALUATOR", "SUPPORTED")
        fb_bad_b = EvaluationFeedbackRecord("fb-2", "model-beta", "cl-2", ts, "REFERENCE_AUDIT", "CONTRADICTED")

        loop.ingest_feedback("ml-1", fb_good_a, task_domain="AUDIT")
        loop.ingest_feedback("ml-2", fb_bad_b, task_domain="AUDIT")

        ranked = loop.rank_models_by_evaluated_support("AUDIT")
        self.assertEqual(ranked[0]["model_or_agent_id"], "model-alpha")
        self.assertFalse(ranked[0]["verified_claim"])
        self.assertEqual(len(loop.history_for("model-alpha")), 1)

        with self.assertRaises(ValueError):
            fb_consensus = EvaluationFeedbackRecord("fb-3", "model-alpha", "cl-3", ts, "MODEL_CONSENSUS", "SUPPORTED")
            loop.ingest_feedback("ml-3", fb_consensus, task_domain="AUDIT")


if __name__ == "__main__":
    unittest.main(verbosity=2)
