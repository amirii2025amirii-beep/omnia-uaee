import unittest
from unittest.mock import patch

from omnia_dev_engine.trust_core_v1.execution_broker import ExecutionReceipt
from omnia_dev_engine.trust_core_v1.ledger_store import SQLiteLedger
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY = b"chain-integrity-test-key-0000000000000"[:32]
FIXED_TS = "2026-01-01T00:00:00+00:00"


def make_receipt(execution_id: str, prev: str) -> ExecutionReceipt:
    return ExecutionReceipt(
        execution_id=execution_id, authorization_id="a-" + execution_id,
        executor_kind="SIMULATED", status="EXECUTION_FAILED",
        requested_at=FIXED_TS, input_digest="d" * 64, error_note="x",
        prev_receipt_hash=prev,
    )


class TestSignatureVerifiedRehydration(unittest.TestCase):
    def test_unsigned_receipts_block_rehydration(self) -> None:
        rec1 = make_receipt("x1", "")
        rec2 = make_receipt("x2", rec1.receipt_hash)
        with patch.object(SQLiteLedger, "load_receipts", return_value=[rec1, rec2]):
            rt = GovernedRuntime(signing_key=KEY)
        self.assertFalse(rt.chain_rehydrated)
        rt.close()

    def test_broken_chain_still_blocks_rehydration(self) -> None:
        rec1 = make_receipt("x1", "")
        rec2 = make_receipt("x2", "wrong")
        with patch.object(SQLiteLedger, "load_receipts", return_value=[rec1, rec2]):
            rt = GovernedRuntime(signing_key=KEY)
        self.assertFalse(rt.chain_rehydrated)
        rt.close()


class TestBrokenChainBlocksExecution(unittest.TestCase):
    def test_execute_fails_closed_without_side_effects(self) -> None:
        rec1 = make_receipt("x1", "")
        rec2 = make_receipt("x2", "wrong")
        calls = []

        def handler(args):
            calls.append(args)
            return {"text": "should-never-run"}

        with patch.object(SQLiteLedger, "load_receipts", return_value=[rec1, rec2]):
            rt = GovernedRuntime(signing_key=KEY)
        rt.register_executor("SIMULATED", handler)
        try:
            with self.assertRaises(RuntimeError) as cm:
                rt.execute(
                    execution_id="e1", subject_id="agent-1",
                    action_type="DEMO_ACTION", scope="demo",
                    risk_level="LOW", executor_kind="SIMULATED",
                    arguments={"x": 1},
                )
            self.assertIn("PERSISTED_CHAIN_BROKEN", str(cm.exception))
            self.assertEqual(calls, [])
        finally:
            rt.close()


if __name__ == "__main__":
    unittest.main()
