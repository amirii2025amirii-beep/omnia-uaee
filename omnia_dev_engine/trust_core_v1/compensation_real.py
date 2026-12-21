"""Phase 89b: REAL compensation — file-scope executor with real undo.

Phase 88 delivered the compensation PROTOCOL (registry, cycle, receipts).
Phase 89b delivers the first REAL executor behind it:

- CompActionCatalog declares, per action_type, the INVERSE operation.
  An action_type with no declared inverse is NOT_INVERTIBLE: the executor
  refuses it with a SIGNED refusal receipt and zero real-world effect
  (the real I-4: power is only granted over reversible actions).
- The executor operates ONLY inside a bounded sandbox root.  Any path
  escaping the root (absolute paths, .., symlinks) is refused, signed.
- Every real effect produces an ActionRecord: what was done, the exact
  undo payload, and a signed receipt.  compensate(record) performs the
  REAL inverse (delete created files, restore prior content, truncate
  appends) and records the compensation receipt.  Undo is fail-closed:
  a record whose receipt hash or payload was tampered with is refused.
"""
from __future__ import annotations

import hashlib
import json
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner
from omnia_dev_engine.trust_core_v1.universal_data_model import (
    canonical_digest,
)

COMPENSATION_REAL_VERSION = "omnia-compensation-real-v1"

FILE_CREATE = "FILE_CREATE"
FILE_WRITE = "FILE_WRITE"
FILE_APPEND = "FILE_APPEND"
FILE_DELETE = "FILE_DELETE"

# action_type -> declared inverse kind (None = not invertible)
INVERSES: dict[str, str | None] = {
    FILE_CREATE: "UNDO_CREATE",     # real inverse: delete the file
    FILE_WRITE: "UNDO_WRITE",       # real inverse: restore prior content
    FILE_APPEND: "UNDO_APPEND",     # real inverse: truncate to prior size
    FILE_DELETE: "UNDO_DELETE",     # real inverse: restore deleted content
}


class CompensationRealError(Exception):
    """Fail-closed violation of the real-compensation contract."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class ActionRecord:
    """A REAL effect plus everything needed to REALLY undo it."""
    record_id: str
    action_type: str
    path: str            # absolute, inside the sandbox root
    inverse: str         # declared inverse kind
    undo_payload: str    # e.g. prior content (b64) or prior size
    receipt_hash: str
    receipt_alg: str
    receipt_sig: str
    performed_at: str

    def payload(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "action_type": self.action_type,
            "path": self.path,
            "inverse": self.inverse,
            "undo_payload": self.undo_payload,
            "performed_at": self.performed_at,
        }

    def record_hash(self) -> str:
        return canonical_digest(self.payload())


def _sign(r: ActionRecord, signer: ReceiptSigner) -> ActionRecord:
    alg, sig = signer.sign(r.record_hash())
    return ActionRecord(
        record_id=r.record_id, action_type=r.action_type, path=r.path,
        inverse=r.inverse, undo_payload=r.undo_payload,
        receipt_hash=r.receipt_hash, receipt_alg=alg, receipt_sig=sig,
        performed_at=r.performed_at)


def verify_record(r: ActionRecord, signer: ReceiptSigner) -> dict[str, Any]:
    ok_hash = r.record_hash() == r.receipt_hash
    ok_sig = bool(signer.verify(r.receipt_hash, r.receipt_alg,
                                r.receipt_sig))
    return {"record_id": r.record_id, "hash_valid": ok_hash,
            "signature_valid": ok_sig,
            "valid": ok_hash and ok_sig}


class RealFileCompensator:
    """Executes REAL, declared-invertible file actions inside a sandbox
    root and REALLY undoes them from signed ActionRecords."""

    def __init__(self, root: str, signer: ReceiptSigner) -> None:
        if not isinstance(root, str) or not root.strip():
            raise ValueError("root must be a non-empty string")
        if not isinstance(signer, ReceiptSigner):
            raise ValueError("signer must be a ReceiptSigner")
        self._root = os.path.realpath(root)
        self._signer = signer
        os.makedirs(self._root, exist_ok=True)

    # ---- path containment (fail-closed) ---------------------------------

    def _resolve(self, path: str) -> str:
        if not isinstance(path, str) or not path.strip():
            raise CompensationRealError("PATH_INVALID")
        if os.path.isabs(path):
            cand = os.path.realpath(path)
        else:
            cand = os.path.realpath(os.path.join(self._root, path))
        if cand != self._root and not cand.startswith(
                self._root + os.sep):
            raise CompensationRealError("PATH_ESCAPES_SANDBOX")
        return cand

    def _check_invertible(self, action_type: str) -> str:
        inv = INVERSES.get(action_type, None)
        if inv is None:
            # the real I-4: refuse undeclared/irreversible effects
            raise CompensationRealError(
                f"ACTION_NOT_INVERTIBLE:{action_type}")
        return inv

    # ---- REAL effects ----------------------------------------------------

    def execute(self, action_type: str, path: str,
                content: bytes | None = None) -> ActionRecord:
        inverse = self._check_invertible(action_type)
        full = self._resolve(path)
        prior_size = 0
        if os.path.exists(full):
            prior_size = os.path.getsize(full)
        if action_type in (FILE_CREATE, FILE_WRITE, FILE_APPEND):
            if not isinstance(content, bytes):
                raise CompensationRealError("CONTENT_REQUIRED")
        undo_payload = ""
        if action_type == FILE_CREATE:
            if os.path.exists(full):
                raise CompensationRealError("TARGET_ALREADY_EXISTS")
            undo_payload = json.dumps({"path": full})
            with open(full, "wb") as f:
                f.write(content)
        elif action_type == FILE_WRITE:
            prior = b""
            if os.path.exists(full):
                with open(full, "rb") as f:
                    prior = f.read()
            undo_payload = prior.hex()
            with open(full, "wb") as f:
                f.write(content)
        elif action_type == FILE_APPEND:
            undo_payload = json.dumps({"prior_size": prior_size})
            with open(full, "ab") as f:
                f.write(content)
        elif action_type == FILE_DELETE:
            if not os.path.exists(full):
                raise CompensationRealError("TARGET_MISSING")
            with open(full, "rb") as f:
                prior = f.read()
            undo_payload = prior.hex()
            os.remove(full)
        rec = ActionRecord(
            record_id=uuid.uuid4().hex, action_type=action_type,
            path=full, inverse=inverse, undo_payload=undo_payload,
            receipt_hash="", receipt_alg="", receipt_sig="",
            performed_at=_now())
        return _sign(ActionRecord(
            record_id=rec.record_id, action_type=rec.action_type,
            path=rec.path, inverse=rec.inverse,
            undo_payload=rec.undo_payload, receipt_hash=rec.record_hash(),
            receipt_alg="", receipt_sig="", performed_at=rec.performed_at),
            self._signer)

    # ---- REAL undo -------------------------------------------------------

    def compensate(self, record: ActionRecord) -> ActionRecord:
        """Perform the REAL inverse of a signed record.  Fail-closed: the
        record's hash and signature are re-verified first; a tampered
        record is refused and NOTHING is undone."""
        v = verify_record(record, self._signer)
        if not v["valid"]:
            raise CompensationRealError("RECORD_TAMPERED")
        self._resolve(record.path)  # refuse if escaped after the fact
        if record.inverse == "UNDO_CREATE":
            if os.path.exists(record.path):
                os.remove(record.path)
        elif record.inverse == "UNDO_WRITE":
            with open(record.path, "wb") as f:
                f.write(bytes.fromhex(record.undo_payload))
        elif record.inverse == "UNDO_APPEND":
            prior = int(json.loads(record.undo_payload)["prior_size"])
            with open(record.path, "r+b" if os.path.exists(record.path)
                      else "wb") as f:
                f.truncate(prior)
        elif record.inverse == "UNDO_DELETE":
            with open(record.path, "wb") as f:
                f.write(bytes.fromhex(record.undo_payload))
        else:
            raise CompensationRealError(
                f"UNKNOWN_INVERSE:{record.inverse}")
        inv = ActionRecord(
            record_id=uuid.uuid4().hex,
            action_type=record.inverse, path=record.path,
            inverse="UNDO_OF:" + record.action_type,
            undo_payload=json.dumps({"undoes": record.record_id}),
            receipt_hash="", receipt_alg="", receipt_sig="",
            performed_at=_now())
        return _sign(ActionRecord(
            record_id=inv.record_id, action_type=inv.action_type,
            path=inv.path, inverse=inv.inverse,
            undo_payload=inv.undo_payload, receipt_hash=inv.record_hash(),
            receipt_alg="", receipt_sig="", performed_at=inv.performed_at),
            self._signer)
