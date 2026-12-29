# DEPRECATED (OMNIA queue step 055, Phase 94M Phase 2, 2026-12-29):
# jarvis-legacy tree test - kept as-is per docs/OMNIA_LEGACY_TREE_DISPOSITION_20261229.md.
# Gradual merge into omnia_dev_engine is planned (queue step 056). Do NOT extend this file.
import tempfile
import unittest
from pathlib import Path

from jarvis.trust.claim_engine_v1 import (
    ClaimEngine,
    ClaimRelation,
    EpistemicStatus,
    InvalidTransition,
)


class ClaimEngineV1Tests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "claims_test.db"
        self.engine = ClaimEngine(self.db_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def create_claim(self, status=EpistemicStatus.UNKNOWN, **kwargs):
        claim_text = kwargs.pop("claim_text", "Test claim")
        return self.engine.create_claim(
            claim_text,
            claim_type="security",
            scope="local-test",
            issuer_id="test-agent",
            status=status,
            **kwargs,
        )

    def test_create_claim_defaults_to_unknown(self):
        claim_id = self.create_claim()
        claim = self.engine.get_claim(claim_id)
        self.assertEqual(claim["status"], "UNKNOWN")

    def test_deterministic_claim_id(self):
        first = self.create_claim()
        second = self.create_claim()
        self.assertEqual(first, second)

    def test_initial_status_rejects_verified(self):
        with self.assertRaises(InvalidTransition):
            self.create_claim(status=EpistemicStatus.VERIFIED)

    def test_unknown_to_observed(self):
        claim_id = self.create_claim()
        self.engine.transition(
            claim_id, EpistemicStatus.OBSERVED,
            actor_id="reviewer", reason="Direct observation",
        )
        self.assertEqual(self.engine.get_claim(claim_id)["status"], "OBSERVED")

    def test_verified_requires_validation_reference(self):
        claim_id = self.create_claim(EpistemicStatus.OBSERVED)
        with self.assertRaises(InvalidTransition):
            self.engine.transition(
                claim_id, EpistemicStatus.VERIFIED,
                actor_id="reviewer", reason="Verification",
            )

    def test_verified_accepts_external_reference(self):
        claim_id = self.create_claim(EpistemicStatus.OBSERVED)
        self.engine.transition(
            claim_id, EpistemicStatus.VERIFIED,
            actor_id="reviewer",
            reason="Independent validation supplied",
            validation_ref="validation-record-001",
            validator_id="independent-validator",
        )
        self.assertEqual(self.engine.get_claim(claim_id)["status"], "VERIFIED")

    def test_revoked_is_terminal(self):
        claim_id = self.create_claim()
        self.engine.transition(
            claim_id, EpistemicStatus.REVOKED,
            actor_id="reviewer", reason="Revocation",
        )
        with self.assertRaises(InvalidTransition):
            self.engine.transition(
                claim_id, EpistemicStatus.OBSERVED,
                actor_id="reviewer", reason="Attempted reopening",
            )

    def test_history_is_recorded(self):
        claim_id = self.create_claim()
        self.engine.transition(
            claim_id, EpistemicStatus.OBSERVED,
            actor_id="reviewer", reason="Observation",
        )
        history = self.engine.get_history(claim_id)
        self.assertEqual(len(history), 2)
        self.assertEqual(history[-1]["previous_status"], "UNKNOWN")
        self.assertEqual(history[-1]["new_status"], "OBSERVED")

    def test_naive_timestamp_is_rejected(self):
        with self.assertRaises(ValueError):
            self.create_claim(valid_from="2026-12-08T10:00:00")

    def test_invalid_validity_range_is_rejected(self):
        with self.assertRaises(ValueError):
            self.create_claim(
                valid_from="2026-12-09T10:00:00Z",
                valid_until="2026-12-08T10:00:00Z",
            )

    def test_claim_relation(self):
        first = self.create_claim()
        second = self.create_claim(
            claim_text="Different claim",
        )
        self.engine.add_relation(
            first, second, ClaimRelation.SUPPORTS,
            actor_id="test-agent", reason="Test relation",
        )
        self.assertEqual(len(self.engine.get_relations(first)), 1)

    def test_self_relation_is_rejected(self):
        claim_id = self.create_claim()
        with self.assertRaises(ValueError):
            self.engine.add_relation(
                claim_id, claim_id, ClaimRelation.SUPPORTS,
                actor_id="test-agent", reason="Invalid self relation",
            )

    def test_unknown_claim_lookup(self):
        self.assertIsNone(self.engine.get_claim("missing-claim"))

    def test_missing_claim_transition(self):
        with self.assertRaises(Exception):
            self.engine.transition(
                "missing-claim", EpistemicStatus.OBSERVED,
                actor_id="reviewer", reason="Missing claim",
            )

    def test_history_rejects_update(self):
            claim_id = self.create_claim()
            with self.engine._connect() as db:
                with self.assertRaises(Exception):
                    db.execute(
                        "UPDATE claim_history SET reason = 'tampered' WHERE claim_id = ?",
                        (claim_id,),
                    )

    def test_history_rejects_delete(self):
            claim_id = self.create_claim()
            with self.engine._connect() as db:
                with self.assertRaises(Exception):
                    db.execute(
                        "DELETE FROM claim_history WHERE claim_id = ?",
                        (claim_id,),
                    )

    def test_failed_history_insert_rolls_back_status(self):
            claim_id = self.create_claim()
            with self.engine._connect() as db:
                db.execute("""
                    CREATE TRIGGER reject_test_history
                    BEFORE INSERT ON claim_history
                    WHEN NEW.new_status = 'OBSERVED'
                    BEGIN
                        SELECT RAISE(ABORT, 'forced history failure');
                    END;
                """)

            with self.assertRaises(Exception):
                self.engine.transition(
                    claim_id,
                    EpistemicStatus.OBSERVED,
                    actor_id="reviewer",
                    reason="Atomicity test",
                )

            self.assertEqual(self.engine.get_claim(claim_id)["status"], "UNKNOWN")
            self.assertEqual(len(self.engine.get_history(claim_id)), 1)
if __name__ == "__main__":
    unittest.main(verbosity=2)
