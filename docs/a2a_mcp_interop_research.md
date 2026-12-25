# A2A / MCP Interop Research — OMNIA under a stdlib-only constraint

Status: research note (Phase 94B). No code in this document is a
commitment; every proposal must pass the sandbox-first protocol before
any device delivery.

## 1. Constraints

- Device: Termux/Android, Python 3.13, **stdlib only** (no pip deps).
- Every remote actor is untrusted by default (PolicyEngine default-deny).
- Every trust decision must produce auditable receipts.
- Keys come from env only; fail-closed on absence.

## 2. MCP (Model Context Protocol)

Wire form: JSON-RPC 2.0 over stdio or HTTP.  A "tool" is a callable the
model may ask for; the risk is that tool output is model-facing input
that was produced outside OMNIA's trust perimeter.

What OMNIA already has (device-verified):
- `MCP_CALL` exists in `ALLOWED_EXECUTOR_KINDS`; a governed MCP call can
  ride the existing broker/gate path like any other kind.
- `test_mcp_governance_bridge` and `test_http_tools` are green in the
  runner, i.e. the governance bridge contract already exists.
- Receipt signing and hash-chained ledgers give tamper-evident records
  of what was invoked and what came back (output_digest).

Proposed mapping (future phase):
1. An MCP tool call is planned as a step whose `executor_kind` is
   `MCP_CALL` and therefore **requires an explicit REVIEW policy with
   requires_human_approval=True** — same gate as EVALUATION/EVIDENCE.
2. The tool's JSON-RPC response is never executed: it is parsed,
   digested (`canonical_digest`), and stored as evidence with a receipt.
3. Tool identity is pinned: server name + tool name + params digest are
   part of the receipt; a changed tool manifest invalidates the pin and
   re-escalates to human approval.

## 3. A2A (Agent-to-Agent)

Wire form: JSON "Agent Card" discovery + task envelopes (submit, get,
artifacts).  An A2A peer is effectively a remote agent speaking a
documented envelope.

What OMNIA already has: the federation transport (Phase 91) —
SEAL (canonical digest of sealed fields), FRESHNESS (max_age/skew),
REPLAY (sqlite seen-store), TRUST (allowlist), QUARANTINE (two fates
only).  This is exactly the trust kernel A2A needs.

Proposed mapping:
1. An A2A peer is a federation peer: its agent id must be on the
   transport allowlist before any envelope is parsed.
2. An Agent Card is data, not trust: it is quarantined like any other
   untrusted wire payload; the allowlist is human-managed, never
   self-declared by the peer.
3. `tasks/send` maps to a sealed inbound envelope; OMNIA's answer maps
   to a sealed outbound envelope with its own receipt chain.
4. A2A auth (JWT/OAuth in the wild) is replaced, under stdlib-only and
   fail-closed rules, by HMAC receipt signatures over sealed envelopes
   with shared per-peer keys — rotation-aware (see 94D).

## 4. Transport gap (honest statement)

Phase 91's transport is a local spool: no socket is opened today.  A
future network layer, stdlib-only, would use `http.server` +
`ssl` (server) and `urllib.request` (client).  Non-negotiables: bind
loopback by default, network off unless a REVIEW policy enables it,
every inbound frame goes through SEAL/FRESHNESS/REPLAY/QUARANTINE
before any parse beyond envelope framing.

## 5. Decision matrix

| Option | Fits stdlib-only | Fits fail-closed | Effort | Verdict |
|---|---|---|---|---|
| Governed MCP_CALL step (policy-gated, receipted) | yes | yes | medium | adopt (later phase) |
| A2A peer = federation peer + HMAC envelopes | yes | yes | medium | adopt (later phase) |
| Network transport (http.server/urllib + ssl) | yes | with guards | high | design now, build later |
| A2A JWT/OAuth as-is | no (deps) | no | — | reject for now |
