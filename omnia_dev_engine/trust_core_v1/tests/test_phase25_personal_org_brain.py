from __future__ import annotations

import unittest

from omnia_dev_engine.trust_core_v1.personal_org_brain import PersonalOrgBrain


class Phase25PersonalOrgBrainTests(unittest.TestCase):
    def test_ingestion_retrieval_evidence_linking_and_origin_separation(self) -> None:
        ts = "2026-12-09T21:35:00Z"
        brain = PersonalOrgBrain()
        chunks = brain.ingest_and_chunk(
            doc_id="doc-arch-01",
            source_id="src-doc-01",
            raw_text="Default-deny authorization governs sensitive actions.\nEvidence links keep provenance auditable.",
            ingested_at=ts,
            max_chars=80,
        )
        self.assertGreaterEqual(len(chunks), 2)
        brain.link_evidence_to_chunk(chunks[0].chunk_id, "ev-auth-01")

        found = brain.retrieve("authorization")
        self.assertEqual(len(found), 1)

        pkg = brain.compose_grounded_response(
            response_id="resp-1",
            query="How are authorization and synthesis separated?",
            created_at=ts,
            matched_chunks=found,
            model_synthesis_notes=["Proposed grouping for operational review only."],
        )
        self.assertEqual(pkg.internal_document_segments[0]["origin_kind"], "INTERNAL_DOCUMENT")
        self.assertEqual(pkg.internal_document_segments[0]["evidence_ids"], ["ev-auth-01"])
        self.assertEqual(pkg.model_reasoning_segments[0]["origin_kind"], "MODEL_REASONING_SYNTHESIS")
        self.assertFalse(pkg.model_reasoning_segments[0]["grounded_in_document"])
        self.assertFalse(pkg.verified)
        self.assertEqual(pkg.epistemic_state, "UNKNOWN")


if __name__ == "__main__":
    unittest.main(verbosity=2)
