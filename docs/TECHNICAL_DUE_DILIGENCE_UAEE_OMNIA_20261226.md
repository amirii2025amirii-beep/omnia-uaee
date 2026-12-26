# UAEE + OMNIA — Technical Due Diligence (Competitive)

Date: 2026-12-26
Repo state: master @ 836919d (Phase 94K-fix2); five-condition
integration audit complete; runner green at HEAD
Audience: prospective technical partner / acquirer
Status: internal draft — human-approved facts only

## 0. Method: a claim is not evidence

Every statement in this document carries one grade:

- [D]  designed — architecture or policy only, no merged code yet
- [I]  implemented — code merged in-repo with targeted tests, commit cited
- [V]  verified — executed on the production device with a logged receipt
       (commit hash, test counts, live output), reproducible from the repo
- [CV] competitor-verified — vendor claim checked against public primary
       sources on 2026-12-26 (sources in section 5)
- [CA] competitor-asserted — vendor marketing claim, not independently audited

This grading mirrors the OMNIA epistemic chain:
UNKNOWN -> OBSERVED -> SUPPORTED -> VERIFIED -> AUTHORIZED -> EXECUTED ->
RECORDED -> AUDITED. A due-diligence document that hides its own grading
would contradict the system it describes. Accordingly, nothing in this
document is claimed VERIFIED unless it has a commit, a test, or a live
device receipt behind it.

## 1. Executive summary

UAEE + OMNIA is an evidence-centric trust infrastructure for autonomous
AI systems. UAEE extracts, hashes, classifies and cross-checks evidence
from historical and scattered sources while preserving origin and
epistemic status (UNKNOWN is a first-class state and is never silently
upgraded). OMNIA binds that evidence layer to agent identity,
authorization, fail-closed execution gates and append-only audit
receipts.

Current honest position [V]: a research-grade prototype on a single
device. The five-condition integration audit is modeled in code; the
device run has VERIFIED conditions 1-4 (full filesystem hash coverage
89,027 entries; 53,916-file backfill with 8/8 independent rehash;
provenance ledger with two live receipts, one SUPPORTED, one fail-closed
UNKNOWN). Condition 5 (duplicate/missing classification) VERIFIED on
device: 89,027 records classified in 42.4s, 4,072 record-duplicate
groups under an explicit RECORD_DUPLICATION_ONLY policy, 0 path
conflicts. Production readiness: NOT_ESTABLISHED.

## 2. Architecture: what the combined stack actually is

The value proposition is the linkage, not either layer alone [D->I]:

    SOURCE
      -> DISCOVERY (id + path + sha256 recorded at link time) [I]
      -> EVIDENCE EXTRACTION (manifest, hash, classification) [V]
      -> PROVENANCE LEDGER (append-only jsonl, fail-closed)   [I/V]
      -> CLAIM / EVIDENCE GRAPH (conflict reported, never
         auto-resolved)                                       [I]
      -> VALIDATION (bridge verify; sensitive/third-party
         sources stay UNKNOWN by policy)                      [I/V]
      -> OMNIA TRUST CORE (agent identity, Ed25519 keys)      [V]
      -> AUTHORIZATION (gate DENYs on anything not SUPPORTED) [I]
      -> EXECUTION (fail-closed; keys never printed)          [V]
      -> AUDIT RECEIPT (signed, append-only)                  [V]
      -> INDEPENDENT VERIFICATION (manifest + ledger rehashable
         by any third party without trusting the platform)    [I/V]

Design invariants [I/V]: append-only writes only; fail-closed on every
missing or unverifiable input; secrets only from env or 0600 files;
status can only rise with evidence, never by assertion; record
duplication is never conflated with discovery duplication.

## 3. Verified state of the implementation (ours)

Evidence map — every row is repo-verifiable:

| Item | Grade | Evidence (commit / receipt) |
|---|---|---|
| Ed25519 agent identity + key rotation | V | 518477e; ED25519_SMOKE_OK; rotation 10/10 |
| Full-coverage manifest, 89,027 entries | V | manifest_merged3_20261226T140342.jsonl |
| Giants backfill (29 files, size+rehash) | V | manifest_giants_20261226T103940; SPOT_REHASH 3/3 |
| Append-only merge v2 (new paths, no downgrade) | I/V | 11dbbbf; appended 53,916; conflicts: [] |
| Independent rehash outside the bridge | V | 94G2_VERIFY2_OK: DIRECT_REHASH 8/8 |
| Third-party files hashed but excluded from live verification | I/V | 868db4a (94G3 policy); 10/10 EXCLUDED_SENSITIVE |
| Policy-sensitive classification (fail-closed) | I/V | 868db4a; 3 tests; gate DENYs |
| Provenance ledger (discovery<->source, hash at link time) | I/V | 4e318fc; 10 tests |
| Provenance live receipts | V | E1 SUPPORTED 3/3 sources; E2 UNKNOWN (sensitive source); ledger append-only |
| Duplicate/missing classification (condition 5) | V | c8d7082 + fixes; 14 tests; LIVE_94K_OK: 89,027 records, 4,072 groups, 0 conflicts |
| Historical claim anchors under manifest | V | 32 anchors incl. historical_claim_ledger.tsv (260,598 B) all IN_MANIFEST |

Test posture [V]: targeted suites green on device — 12 manifest-merge,
10 provenance, 3 bridge-policy, 14 duplicate-audit — plus the full
governance runner (ALL_GOVERNANCE_CHECKS_PASSED /
ALL_OMNIA_TESTS_PASSED) green at HEAD.

### 3.1 Self-audit of the audit tooling [V]

The 94K chain contains three receipted correction commits, each one a
case where our own new tool failed our own standards and was repaired
with evidence:

1. c82aeb8 — the fail-closed loader treated hash-less manifest records
   as corruption and crashed on the real merged manifest (line 37).
   Correction: a record with a path but no sha256 is an undigested
   record — counted as unhashed_entries, never classified.
2. 666cf96 — a substring-token runner patch split the module name
   test_provenance_lineage, silently dropping a green module and
   injecting a nonexistent one (0 tests, runner exit). Diagnosed from
   git diff evidence, repaired. The incident also exposed that
   tests/test_provenance.py had never been in the runner — a latent
   coverage gap, now closed. Lesson recorded: token patches must
   respect word boundaries.
3. 836919d — the missing_on_disk policy used isfile() and flagged 20
   real top-level UAEE directories as missing. Correction: absence is
   measured by os.path.exists; on-disk unhashed directories are
   counted as dir_entries (14 unit tests).

We consider these incidents evidence FOR the audit claims above: the
same discipline (receipt, diff, fail-closed gates) that audits agents
audited its own tooling, and every repair is a commit with tests.

## 4. Competitive landscape (independently checked 2026-12-26)

### 4.1 Praesidia — nearest direct competitor [CV]

praesidia.ai. Sells an agent control plane in three planes (control,
runtime, evidence): Agent Identity, Runtime Policy Enforcement, Agent
Discovery, MCP Governance, AI System Graph, Signed Audit Trail, Evidence
Export, Offline Verification, Compliance Mapping. Audit trail is
append-only, hash-chained and signed; BYOK; Sigstore Rekor opt-in;
offline Apache-2.0 verifier npm package @praesidia/audit-verifier;
observe/enforce modes; free developer plan.

Notably, Praesidia itself states: "A signed record shows it was not
changed afterwards. It does not show that every action was captured."
That admission is precisely the epistemic stance UAEE was built around.

### 4.2 Credo AI — enterprise governance [CV]

credo.ai. AI Agent Registry, Risk Assessment, Governance, Regulatory
Compliance, Audit Artifacts. Agent Governor (policy -> executable
controls, runtime observe/enforce) is explicitly labeled Research
Preview on the vendor's own product page.

### 4.3 Check Point / Lakera — agent runtime security [CV/CA]

Check Point acquired Lakera (~USD 201.8M, October 2025). AI Guardrails:
Agent Discovery, Risk Assessment, Prompt Injection Detection, DLP,
Runtime Guardrails, Agent Behavior Defense, Dangerous Deviation, Tool
Allow-Deny. Detection metrics above 98% are vendor-asserted [CA], not
independently audited.

### 4.4 Arize Phoenix — open-source observability [CV]

Open source (ELv2/Apache), OpenTelemetry/OpenInference based, fully
self-hostable, 10k+ stars. Tracing, evaluation, datasets,
experimentation. Strong at execution-path reconstruction; not an
evidence-integrity or governance system.

### 4.5 Galileo — evaluation and reliability [CA]

Evaluation, observability, guardrails, agent reliability. Not
independently verified in this pass; treat as adjacent, not core
competition for evidence integrity.

## 5. Comparison (declared capability x verified status)

| Capability | UAEE+OMNIA | Praesidia | Credo AI | Lakera/CP | Phoenix |
|---|---|---|---|---|---|
| Historical evidence extraction | core [V] | not offered [CV] | limited [CV] | no | limited |
| Discovery<->source hash linkage | shipped [V] | runtime-only records [CV] | governance docs [CV] | no | trace lineage |
| UNKNOWN preserved as first-class | core [V] | partial (their own admission) [CV] | risk model | security model | scores |
| Conflict detection, no auto-resolve | shipped [V] | n/a [CV] | n/a | n/a | n/a |
| Agent identity + authorization | shipped [V] | shipped [CV] | Research Preview [CV] | discovery/risk [CV] | out of scope |
| Evidence tied to execution decisions | designed->shipped [I] | shipped [CV] | Research Preview | enforcement [CV] | no |
| Independent off-platform verification | manifest+ledger rehash [I/V] | offline verifier [CV] | audit artifacts | no | no |
| Historical (pre-deployment) evidence | core, 89k files [V] | not offered | limited | no | limited |

Reading: Praesidia wins on runtime breadth, packaging and funding.
Credo wins on enterprise governance workflows. Lakera/Check Point wins
on operational security scale. Nobody else occupies the axis we occupy:
retroactive, origin-preserving, epistemically-strict evidence over
already-existing scattered sources, with UNKNOWN preserved.

## 6. Six differentiators, mapped to code

1. Historical provenance reconstruction — merge chain over
   append-only manifests (manifest_merge.py v2, commit 11dbbbf):
   base 35,101 + giants 29 + backfill2 53,916 + backfill3 10 = 89,027
   entries, conflicts: []. [V]
2. Discovery-source-hash linkage preserved — provenance.py records
   discovery_sha256 at link time; fail-closed codes PROVENANCE_* for
   duplicate id / missing discovery / unmanifested source / empty
   sources (commit 4e318fc). [I/V]
3. Conflict detection over silent choice — merge v2 reports
   conflicts and never downgrades a record. [I/V]
4. UNKNOWN preserved — the bridge refuses to hash
   EXCLUDED_THIRD_PARTY and EXCLUDED_SENSITIVE files; status stays
   UNKNOWN; the gate DENYs (evidence_bridge.py, 868db4a). A fake hash
   in a test yields UNKNOWN, not SUPPORTED. [I/V]
5. Evidence status wired to execution — SUPPORTED is the only state
   that can pass authorization; everything else fail-closes. [I]
6. Platform-independent verification — the manifest, the provenance
   ledger and the duplicate reports are plain JSONL on disk; any third
   party can rehash and audit without trusting OMNIA itself (proven
   when our own audit had to rehash outside the bridge: 94G2_VERIFY2).
   [I/V]

## 7. Praesidia deep-dive: the gap we occupy

Praesidia's evidence plane starts at runtime: it records what passes
through its control plane from the moment an agent is enrolled. Its own
documentation concedes the completeness limit quoted above. What it
does not do [CV], and what UAEE does [V], is retrofit evidence from
historical, scattered, pre-platform sources — 89,027 files across
dozens of project trees — while keeping origin, hashes, classification
and epistemic status intact, and flagging conflicts instead of
resolving them. That is complementary in the best case and a moat in
the defensible case: migrating a Praesidia customer gives them evidence
from enrollment day; UAEE gives them evidence from before the platform
existed.

## 8. Honest limitations (all NOT_ESTABLISHED unless stated)

- External attestation (Sigstore/Rekor or equivalent): not implemented.
  Praesidia has it [CV]; we do not. [D]
- Independent third-party audit of this system itself: not performed.
- Production readiness, multi-tenant operation, horizontal scale: not
  established; single-device, single-maintainer prototype. [V]
- Federation (phase 95), generation (96), multi-agent demo (97):
  designed only. [D]
- Provenance ledger populated for 2 of 32 historical claim anchors;
  population is mechanical but must be executed and receipted. [I]
- Duplicate-classification receipts live in uaee_inventory/ as
  append-only JSON (first run: duplicate_report_20261226T144246.json
  with the 20-directory finding; existence-corrected rerun follows
  commit 836919d).
- Galileo and parts of the Lakera metrics rest on vendor claims [CA].

## 9. Recommendation

Use this document, not a feature list, as the negotiation base. The
defensible claim is narrow and provable: an evidence-centric trust
substrate with fail-closed epistemics, already executed end-to-end on
real data at 89k-file scale, with five receipted commits and a
rehashable audit trail — plus a candid NOT_ESTABLISHED list. Any party
can verify every row of section 3 from the repository alone.
## 10. Errata (2026-12-26, appended after commit b3a78c1)

1. Section 3 row "Historical claim anchors under manifest: 32
   anchors" and section 8 "2 of 32 historical claim anchors": the 32
   is UNTRACED (no script, receipt or data artifact defines it;
   origin searches exhausted 2026-12-26). Mechanical recount from
   historical_claim_ledger.tsv (sha256
   cd201f566defa6c66e91fa0788e950de6a6c76b788af17dfc82911b7f19597da,
   1338 rows; hash matches the existing D-CLAIM-LEDGER-001 discovery
   link): A=68 all distinct files, B=43 claim files, C=36
   verified/supported files, D=59 claim+discovery files. Receipt:
   ~/uaee_inventory/anchor_definitions_20261226T191924.json (sha256
   d02885902efeaa03aa3d42ab68d77c4fc92ca6ff398d59e167449052f1464cee).
   Primary set: B (43). Until population completes, read the
   ledger-population figure as "2 of 43".
2. Condition 5 now has a second receipt:
   duplicate_report_20261226T153046.json (missing_on_disk=[],
   dir_entries=20, unhashed_entries=20), verifying the
   corrected-policy claim in commit 836919d's message.
3. Differentiator 6 ("Platform-independent verification") is
   downgraded from unique to "one of the few": Apeiris
   (apeiris.ai, checked 2026-12-26) pins every artifact by
   SHA-256 in an Ed25519-signed manifest and ships an
   independent verifier for its own corpus. UAEE keeps the
   distinction on historical retrofit evidence. Full study:
   docs/COMPETITIVE_STUDY_UAEE_20261226.md (Phase 94N).
4. Provenance population complete (Phase 94M): 130 CLAIM
   pairs linked, 260 links across both recovery roots;
   source of every link is historical_claim_ledger.tsv
   (EVIDENCE, in-manifest). Receipt:
   ~/uaee_inventory/provenance_links_94M_20261226T200055.jsonl
   (sha256 174d2492ee4ef43de0cd99cd344ace8dc6a597c73a379d0799b34236f731af1f,
   260 lines, mode 0600). Sample live evaluate() on 3 ids:
   SUPPORTED 3/3. Section 8's "2 of 32" and errata item 1's
   "2 of 43" are superseded: population is 260 links over
   130 pairs, fully receipted.
5. Full live re-evaluation sweep (Phase 94P): all 260 links
   SUPPORTED 260/260 (zero UNKNOWN, zero DISCOVERY_CHANGED).
   Receipt: evaluate_sweep_94P_20261226T201228.json (sha256
   c2c61d39bdd724fdb3e09ad163714eaf27f9e2e41bc7a0c3a2fe422feae2a965,
   313 B, 0600), pre-gated against the 94M links file
   (174d2492...). Condition 4 evidence is now
   complete-population.
6. Federation run (Phase 95): node B independently rebuilt the
   EVIDENCE_PACKAGE recovery-root manifest (371 entries,
   live-hashed, sha256
   c476328481e181060a1ebd99416d38bece2e5b5ae2786c9e1e27f7c5d4e9b168)
   and two-node federation against node A (manifest_merged3,
   89,027 entries) showed perfect overlap: 371/371 paths with
   identical hashes (appended 0, upgraded 0, conflicts 0) - an
   independent cross-validation of hashes between two manifests
   built separately. The conflict ledger was written even at
   zero lines ("no conflict" is itself a receipt; sha256
   e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855).
   Federal manifest (new, append-only, merge_manifests_v2):
   25,493,407 B, sha256
   5af4d4a74fdb3d8209ca2a19bc577c9fcb2ec3d6e15dbaad61ff11999454ec2b.
   Code: omnia_dev_engine/integration/federation.py +
   tests/test_federation.py, commit 9803899, 5 tests passed on
   device (pytest, 2026-12-26).
7. Productization executed (Phase 96, commit 052ee45): the one-command
   installer (install_omnia.sh -> setup_omnia.py) was run on-device in
   both modes. Self-verification: full pytest, 770 passed, 13 subtests
   (~105s). Synthetic epistemic demo: UNKNOWN -> SUPPORTED (live
   rehash) -> DENY/DENY/ALLOW gate -> two-node federation (appended 1,
   conflicts []). Full audit: the 260-link sweep re-run by the
   productization path itself returned {'SUPPORTED': 260} - a third
   full-population run independent of 94P, under the same single-source
   caveat (roadmap section 2). Receipts 0600:
   evaluate_sweep_96_20261226T204551.json, 227 B, sha256
   ad3a89591b27bf8b0de2a74a03536222f60e5060e7118e8280e36efca034613f;
   omnia_setup_receipt_20261226T204216.json, 436 B, sha256
   b5b86fdeda5a5a496bd2ee7cd30006c23c89f08f0ed9622a77c2d97564e6c749;
   omnia_setup_receipt_20261226T204405.json, 604 B, sha256
   3d77855206f9bee1d7e6acfd4eced7e1d17638b497ce776ed69a10cb0d27002f.
   Fail-closed behavior exercised live (SETUP_FAIL: PYTEST_FAILED;
   AUDIT_DATA_MISSING on missing data). Onboarding:
   docs/ONBOARDING_20261226.md. Release: annotated tags
   omnia-v0.5.5-95-final @ 2f250a2 and omnia-v0.6-phase96; bundle
   omnia-backup-20261226-204552.bundle (4 refs). Roadmap exit gate R3
   met; R1/R2 (publication + external attestation) remain next.
