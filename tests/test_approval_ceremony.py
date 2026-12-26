"""Phase 94C tests: live positive-approval ceremony.

Drives scripts/approval_ceremony.py end-to-end with scripted human input
against the REAL device modules (runtime facade, approval identity).
"""
import importlib.util
import os
import re
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, "/tmp/omnia")

from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_CEREMONY = os.path.join(_REPO, "scripts", "approval_ceremony.py")
_spec = importlib.util.spec_from_file_location("approval_ceremony",
                                               _CEREMONY)
cer = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cer)

KEY = b"ceremony-test-approver-key-0123456789ab"[:32]


class _Env:
    """Temporary dedicated approval key + env override."""

    def __init__(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="omnia94c-")
        self.key_path = os.path.join(self.tmp, "approval_key")
        with open(self.key_path, "wb") as fh:
            fh.write(KEY)
        os.chmod(self.key_path, 0o600)
        self.prev = os.environ.get("OMNIA_APPROVAL_KEY")
        os.environ["OMNIA_APPROVAL_KEY"] = self.key_path

    def close(self) -> None:
        if self.prev is None:
            os.environ.pop("OMNIA_APPROVAL_KEY", None)
        else:
            os.environ["OMNIA_APPROVAL_KEY"] = self.prev
        shutil.rmtree(self.tmp, ignore_errors=True)


def _ask_factory(signer: ReceiptSigner, decision_word: str):
    def ask(prompt: str) -> str:
        if "decision?" in prompt:
            return decision_word
        m = re.search(r"challenge ([0-9a-f]{32})", prompt)
        if m:
            alg, proof = signer.sign(m.group(1))
            return alg + ":" + proof
        raise AssertionError("unexpected prompt: " + prompt)
    return ask


class TestApprovalCeremony(unittest.TestCase):
    def setUp(self) -> None:
        self.env = _Env()
        self.signer = ReceiptSigner(KEY)

    def tearDown(self) -> None:
        self.env.close()

    def test_approved_path_executes(self) -> None:
        res = cer.run_ceremony(ask=_ask_factory(self.signer, "APPROVE"))
        self.assertEqual(res["status"], "APPROVED_EXECUTED")
        self.assertTrue(res["self_approval_refused"])
        self.assertTrue(res["decision_id"])

    def test_denied_path_stays_blocked(self) -> None:
        res = cer.run_ceremony(ask=_ask_factory(self.signer, "DENY"))
        self.assertEqual(res["status"], "DENIED_BLOCKED")

    def test_decline_records_no_decision(self) -> None:
        res = cer.run_ceremony(ask=_ask_factory(self.signer, "DECLINE"))
        self.assertEqual(res["status"], "DECLINED_BLOCKED")

    def test_bad_proof_fail_closed(self) -> None:
        def ask(prompt: str) -> str:
            if "decision?" in prompt:
                return "APPROVE"
            return "HMAC-SHA256:" + "0" * 64
        res = cer.run_ceremony(ask=ask)
        self.assertEqual(res["status"], "PROOF_INVALID_BLOCKED")

    def test_malformed_proof_fail_closed(self) -> None:
        def ask(prompt: str) -> str:
            if "decision?" in prompt:
                return "APPROVE"
            return "not-a-proof"
        res = cer.run_ceremony(ask=ask)
        self.assertEqual(res["status"],
                         "ACT2_MALFORMED_PROOF_BLOCKED")

    def test_unknown_decision_fail_closed(self) -> None:
        res = cer.run_ceremony(ask=lambda p: "MAYBE")
        self.assertEqual(res["status"],
                         "ACT2_UNKNOWN_DECISION_BLOCKED")

    def test_missing_key_fails_closed(self) -> None:
        with self.assertRaises(cer.CeremonyError) as ctx:
            cer.run_ceremony(
                ask=lambda p: "APPROVE",
                key_path=os.path.join(self.env.tmp, "nope"))
        self.assertEqual(str(ctx.exception), "APPROVAL_KEY_MISSING")

    def test_bad_mode_fails_closed(self) -> None:
        os.chmod(self.env.key_path, 0o644)
        with self.assertRaises(cer.CeremonyError) as ctx:
            cer.run_ceremony(ask=lambda p: "APPROVE")
        self.assertEqual(str(ctx.exception), "APPROVAL_KEY_BAD_MODE")


if __name__ == "__main__":
    unittest.main()
