"""Phase 82: GovernanceProxy — reusable single-writer governance thread.

Extracted behavior-preserving from scripts/parallel_live_demo_openrouter.py
(Phase 79/79c) so ANY component can own a thread-affine GovernedRuntime.

Trust properties:
- A sqlite3 connection accepts calls only from the thread that CREATED it,
  so the GovernedRuntime is constructed INSIDE the governance thread,
  together with all policy/executor configuration (the configure callback).
  A lock — or even a proxy around a main-thread-built runtime — is NOT
  enough.
- Any thread may then submit execute/audit/close requests over a queue and
  block for the result.  Receipts stay fully governed — merely serialized
  onto one thread.
- Fail-closed: if runtime construction or configure() raises, the proxy
  serves that same error to EVERY subsequent request; the governance
  thread never dies and no request is ever answered by an ungoverned path.
- Exceptions raised by execute/audit handlers are captured and re-raised
  in the CALLING thread; the governance loop keeps serving.
"""
from __future__ import annotations

import queue
import threading

from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime


class GovernanceProxy:
    """Single-writer governance thread that OWNS its GovernedRuntime.

    A sqlite3 connection accepts calls only from the thread that CREATED it,
    so the runtime is constructed INSIDE the governance thread, together
    with all policy/executor configuration (the configure callback).  Any
    thread may then submit execute/audit/close requests over a queue and
    block for the result.  Receipts stay fully governed — merely serialized
    onto one thread.
    """

    def __init__(self, db_path, configure, signing_key=None):
        self._db_path = db_path
        self._configure = configure
        self._signing_key = signing_key
        self._requests: queue.Queue = queue.Queue()
        self._rt = None
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        self._ready.wait()

    def _loop(self) -> None:
        try:
            rt = GovernedRuntime(db_path=self._db_path,
                                 signing_key=self._signing_key)
            self._configure(rt)
        except BaseException as exc:  # init failed: serve the error forever
            self._serve_error(exc)
            return
        self._rt = rt
        self._ready.set()
        while True:
            item = self._requests.get()
            if item is None:
                return
            action, kwargs, out_q = item
            try:
                if action == "execute":
                    out_q.put(("OK", self._rt.execute(**kwargs)))
                elif action == "audit":
                    out_q.put(("OK", self._rt.audit(**kwargs)))
                else:  # close
                    self._rt.close()
                    out_q.put(("OK", None))
            except BaseException as exc:  # never kill the governance thread
                out_q.put(("ERR", exc))

    def _serve_error(self, exc) -> None:
        self._ready.set()
        while True:
            item = self._requests.get()
            if item is None:
                return
            _, _, out_q = item
            out_q.put(("ERR", exc))

    def execute(self, **kwargs):
        out_q: queue.Queue = queue.Queue()
        self._requests.put(("execute", kwargs, out_q))
        kind, payload = out_q.get()
        if kind == "ERR":
            raise payload
        return payload

    def audit(self, **kwargs):
        out_q: queue.Queue = queue.Queue()
        self._requests.put(("audit", kwargs, out_q))
        kind, payload = out_q.get()
        if kind == "ERR":
            raise payload
        return payload

    def close(self) -> None:
        out_q: queue.Queue = queue.Queue()
        self._requests.put(("close", {}, out_q))
        out_q.get()
        self._thread.join(timeout=2)
