"""OMNIA Phase 91 — Federation Transport (sealed spool).

Moves signed federation envelopes between nodes over a filesystem
spool (outbox -> channel -> inbox).  stdlib-only and deliberately
transport-agnostic: the envelope contract stays in
federation_envelope.py; this module only adds the WIRE layer:

- SEAL: every wire file binds the envelope with the sender's signer
  over the canonical digest of (transport_version, envelope,
  sealed_at, wire_id).  A file mangled in transit is detected BEFORE
  import and quarantined.
- FRESHNESS: sealed_at must fall inside [now - max_age, now + skew];
  stale or future-dated wires are refused.
- REPLAY: every processed wire_id is recorded in a seen-store; the
  same wire is processed at most once, ever.
- TRUST: only allowlisted sender_ids are accepted; a validly sealed
  wire from an unknown sender is still refused.
- QUARANTINE: anything invalid — including envelopes the
  importer refuses — is moved to quarantine/ with a
  machine-readable meta sidecar; nothing is ever silently deleted.
  Only two fates exist: ACCEPTED (processed/) or QUARANTINED.

NOTE on keys: with the stdlib HMAC ReceiptSigner the seal is
symmetric, so key possession is shared between the peers and sender
identity is enforced by the allowlist.  When the asymmetric
(PyNaCl/Ed25519) path is enabled, per-peer keys tighten this to real
public-key identity.
"""
from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from omnia_dev_engine.trust_core_v1.receipt_signing import ReceiptSigner
from omnia_dev_engine.trust_core_v1.universal_data_model import (
    canonical_digest,
)

FEDERATION_TRANSPORT_VERSION = "omnia-federation-transport-v1"

WIRE_EXTENSION = ".json"
META_EXTENSION = ".meta.json"

STATUS_ACCEPTED = "ACCEPTED"
STATUS_QUARANTINED = "QUARANTINED"

_SEALED_KEYS = ("transport_version", "envelope", "sealed_at", "wire_id")


class FederationTransportError(Exception):
    """Fail-closed violation of the transport contract."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


class SpoolTransport:
    """One node's spool: its outbox, its inbox, its seen-store."""

    def __init__(self, node_id: str, signer: ReceiptSigner, root: str,
                 trusted_sender_ids: set[str] | frozenset[str] | None = None,
                 max_age_seconds: int = 900,
                 future_skew_seconds: int = 60) -> None:
        if not isinstance(node_id, str) or not node_id.strip():
            raise ValueError("node_id must be a non-empty string")
        if not isinstance(signer, ReceiptSigner):
            raise ValueError("signer must be a ReceiptSigner")
        if not isinstance(root, str) or not root.strip():
            raise ValueError("root must be a non-empty string")
        if (not isinstance(max_age_seconds, int)
                or max_age_seconds <= 0):
            raise ValueError("max_age_seconds must be a positive int")
        if (not isinstance(future_skew_seconds, int)
                or future_skew_seconds < 0):
            raise ValueError("future_skew_seconds must be >= 0")
        self._node_id = node_id
        self._signer = signer
        self._root = os.path.realpath(root)
        self._trusted = frozenset(trusted_sender_ids or ())
        self._max_age = max_age_seconds
        self._skew = future_skew_seconds
        self._outbox = os.path.join(self._root, "outbox")
        self._inbox = os.path.join(self._root, "inbox")
        self._quarantine = os.path.join(self._root, "quarantine")
        self._processed = os.path.join(self._root, "processed")
        for d in (self._root, self._outbox, self._inbox,
                  self._quarantine, self._processed):
            os.makedirs(d, exist_ok=True)
        self._seen_db = os.path.join(self._root, "seen.sqlite3")
        db = sqlite3.connect(self._seen_db)
        db.execute(
            "CREATE TABLE IF NOT EXISTS seen ("
            "wire_id TEXT PRIMARY KEY, sender_id TEXT NOT NULL,"
            "status TEXT NOT NULL, sealed_at TEXT NOT NULL,"
            "processed_at TEXT NOT NULL)")
        db.commit()
        db.close()

    # ---- send (seal + outbox) ----------------------------------------------

    def _seal(self, envelope: dict[str, Any], wire_id: str,
              sealed_at: str) -> dict[str, Any]:
        unsigned = {"transport_version": FEDERATION_TRANSPORT_VERSION,
                    "envelope": envelope, "sealed_at": sealed_at,
                    "wire_id": wire_id}
        alg, sig = self._signer.sign(canonical_digest(unsigned))
        wire = dict(unsigned)
        wire["seal_alg"] = alg
        wire["seal_sig"] = sig
        return wire

    def send(self, envelope: dict[str, Any]) -> str:
        """Seal an exported envelope and drop it in this node's outbox."""
        if not isinstance(envelope, dict):
            raise FederationTransportError("ENVELOPE_MUST_BE_DICT")
        if envelope.get("sender_id") != self._node_id:
            raise FederationTransportError("SENDER_ID_MISMATCH")
        wire_id = uuid.uuid4().hex
        wire = self._seal(envelope, wire_id, _now().isoformat())
        path = os.path.join(self._outbox, wire_id + WIRE_EXTENSION)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(wire, f, sort_keys=True, ensure_ascii=False)
        return wire_id

    # ---- receive (verify + delegate + quarantine) ---------------------------

    def receive_all(self, importer: Any) -> list[dict[str, Any]]:
        """Process every wire in the inbox, oldest name first."""
        if importer is None or not hasattr(importer, "import_envelope"):
            raise FederationTransportError("IMPORTER_REQUIRED")
        names = sorted(n for n in os.listdir(self._inbox)
                       if n.endswith(WIRE_EXTENSION))
        return [self._receive_one(os.path.join(self._inbox, n), importer)
                for n in names]

    def _receive_one(self, path: str,
                     importer: Any) -> dict[str, Any]:
        wire_id = os.path.basename(path)[:-len(WIRE_EXTENSION)]
        try:
            with open(path, "r") as f:
                wire = json.load(f)
        except Exception:
            return self._quarantine_wire(path, wire_id, ["BAD_JSON"],
                                    sender="", sealed_at="")
        if not isinstance(wire, dict):
            return self._quarantine_wire(path, wire_id, ["WIRE_MALFORMED"],
                                    sender="", sealed_at="")
        if wire.get("transport_version") != FEDERATION_TRANSPORT_VERSION:
            return self._quarantine_wire(path, wire_id,
                                    ["UNSUPPORTED_TRANSPORT_VERSION"],
                                    sender="", sealed_at="")
        envelope = wire.get("envelope")
        sealed_at = wire.get("sealed_at")
        if (not isinstance(envelope, dict)
                or not isinstance(sealed_at, str)
                or wire.get("wire_id") != wire_id):
            return self._quarantine_wire(path, wire_id, ["WIRE_MALFORMED"],
                                    sender="", sealed_at="")
        sender = envelope.get("sender_id")
        if self._seen_contains(wire_id):
            return self._quarantine_wire(path, wire_id, ["REPLAY_DETECTED"],
                                    sender=str(sender or ""),
                                    sealed_at=sealed_at)
        try:
            sealed_dt = datetime.fromisoformat(sealed_at)
        except ValueError:
            return self._quarantine_wire(path, wire_id, ["SEALED_AT_INVALID"],
                                    sender=str(sender or ""),
                                    sealed_at=sealed_at)
        now = _now()
        if sealed_dt > now + timedelta(seconds=self._skew):
            return self._quarantine_wire(path, wire_id, ["SEALED_IN_FUTURE"],
                                    sender=str(sender or ""),
                                    sealed_at=sealed_at)
        if now - sealed_dt > timedelta(seconds=self._max_age):
            return self._quarantine_wire(path, wire_id, ["ENVELOPE_STALE"],
                                    sender=str(sender or ""),
                                    sealed_at=sealed_at)
        unsigned = {k: wire[k] for k in _SEALED_KEYS}
        if not self._signer.verify(canonical_digest(unsigned),
                                   wire.get("seal_alg", ""),
                                   wire.get("seal_sig", "")):
            return self._quarantine_wire(path, wire_id, ["SEAL_INVALID"],
                                    sender=str(sender or ""),
                                    sealed_at=sealed_at)
        if (not isinstance(sender, str)
                or sender not in self._trusted):
            return self._quarantine_wire(path, wire_id, ["UNTRUSTED_SENDER"],
                                    sender=str(sender or ""),
                                    sealed_at=sealed_at)
        imp = importer.import_envelope(envelope)
        if imp.get("status") == STATUS_ACCEPTED:
            self._record_seen(wire_id, sender, STATUS_ACCEPTED,
                              sealed_at)
            self._move(path, os.path.join(self._processed,
                                          wire_id + WIRE_EXTENSION))
            return {"wire_id": wire_id, "status": STATUS_ACCEPTED,
                    "reasons": [],
                    "receipt_count": imp.get("receipt_count", 0)}
        # importer refused it: quarantine WITH its reasons (auditable)
        reasons = list(imp.get("reasons", [])) or ["IMPORTER_REJECTED"]
        return self._quarantine_wire(path, wire_id, reasons,
                                     sender=sender,
                                     sealed_at=sealed_at)

    # ---- internal plumbing --------------------------------------------------

    def _quarantine_wire(self, path: str, wire_id: str, reasons: list[str],
                    sender: str, sealed_at: str,
                    seen_recorded: bool = False) -> dict[str, Any]:
        if not seen_recorded:
            self._record_seen(wire_id, sender, STATUS_QUARANTINED,
                              sealed_at)
        dest = os.path.join(self._quarantine, wire_id + WIRE_EXTENSION)
        self._move(path, dest)
        meta = {"wire_id": wire_id, "reasons": reasons,
                "sender_id": sender, "sealed_at": sealed_at,
                "node_id": self._node_id,
                "processed_at": _now().isoformat()}
        with open(os.path.join(self._quarantine,
                               wire_id + META_EXTENSION), "w") as f:
            json.dump(meta, f, sort_keys=True, ensure_ascii=False)
        return {"wire_id": wire_id, "status": STATUS_QUARANTINED,
                "reasons": reasons, "receipt_count": 0}

    def _move(self, src: str, dest: str) -> None:
        if os.path.exists(dest):
            os.remove(dest)
        os.replace(src, dest)

    def _record_seen(self, wire_id: str, sender: str, status: str,
                     sealed_at: str) -> None:
        db = sqlite3.connect(self._seen_db)
        db.execute(
            "INSERT OR IGNORE INTO seen (wire_id, sender_id, status,"
            " sealed_at, processed_at) VALUES (?,?,?,?,?)",
            (wire_id, sender, status, sealed_at, _now().isoformat()))
        db.commit()
        db.close()

    def _seen_contains(self, wire_id: str) -> bool:
        db = sqlite3.connect(self._seen_db)
        try:
            row = db.execute(
                "SELECT 1 FROM seen WHERE wire_id = ? LIMIT 1",
                (wire_id,)).fetchone()
            return row is not None
        finally:
            db.close()

    def stats(self) -> dict[str, int]:
        def count(d: str, ext: str = WIRE_EXTENSION) -> int:
            return len([n for n in os.listdir(d)
                        if n.endswith(ext)])
        db = sqlite3.connect(self._seen_db)
        try:
            seen = db.execute("SELECT COUNT(*) FROM seen").fetchone()[0]
        finally:
            db.close()
        return {"outbox": count(self._outbox), "inbox": count(self._inbox),
                "processed": count(self._processed),
                "quarantined": count(self._quarantine), "seen": seen}
