from __future__ import annotations

import unittest

from omnia_dev_engine.trust_core_v1.knowledge_graph import (
    EvaluationFeedbackRecord,
    KnowledgeEdge,
    KnowledgeGraphFoundation,
    KnowledgeNode,
)


class Phase21KnowledgeGraphFeedbackFoundationTests(unittest.TestCase):
    def test_kg_nodes_edges_and_rejects_consensus_only_feedback(self) -> None:
        ts = "2026-12-09T20:50:00Z"
        kg = KnowledgeGraphFoundation()
        kg.add_node(KnowledgeNode("src-1", "SOURCE", "Technical Spec", ts))
        kg.add_node(KnowledgeNode("cl-1", "CLAIM", "Modular KG layer", ts))
        kg.add_edge(KnowledgeEdge("ed-1", "src-1", "DERIVED_FROM", "cl-1", ts, evidence_ids=("ev-1",)))

        self.assertEqual(kg._nodes["cl-1"].epistemic_state, "UNKNOWN")
        self.assertEqual(len(kg.neighbors("cl-1", "DERIVED_FROM")), 1)

        with self.assertRaises(ValueError):
            kg.record_evaluation_feedback(
                EvaluationFeedbackRecord("fb-bad", "mod-a", "cl-1", ts, "MODEL_CONSENSUS", "SUPPORTED")
            )

        fb = kg.record_evaluation_feedback(
            EvaluationFeedbackRecord("fb-1", "eval-harness-01", "cl-1", ts, "INDEPENDENT_EVALUATOR", "SUPPORTED", "Linked to ev-1")
        )
        self.assertEqual(fb.outcome_state, "SUPPORTED")
        self.assertEqual(kg._nodes["cl-1"].epistemic_state, "SUPPORTED")
        self.assertEqual(len(kg.feedback_for_claim("cl-1")), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
