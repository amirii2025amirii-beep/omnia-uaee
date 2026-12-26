# OMNIA + UAEE — Architecture Document, Integration Layer (Phases 94A-94K)

Date: 2026-12-26
Repo state: master @ b3a78c1 (docs/TDD committed); runner green at HEAD
Companion document: docs/TECHNICAL_DUE_DILIGENCE_UAEE_OMNIA_20261226.md
Grading: same D / I / V / CV / CA scheme as the TDD document

## 1. Purpose

This document records, in one dated place, what the integration layer
actually is after phases 90-94: components, data artifacts, policies,
the five-condition audit framework, the phase timeline with commit
hashes, and the hard-lessons ledger. It is written to be re-read in six
months without needing the chat history. Nothing here is claimed
VERIFIED without a commit, a test, or a live receipt.

## 2. Component map (integration layer)

All under omnia_dev_engine/integration/, each with a targeted test
module under tests/ and inclusion in scripts/run_omnia_tests.sh:

| Component | Role | Tests | Key commit |
|---|---|---|---|
| evidence_bridge.py | classifies every path (EVIDENCE / EXCLUDED_THIRD_PARTY / EXCLUDED_SENSITIVE); verifies only CLASS_EVIDENCE files by live rehash; policy classes stay UNKNOWN, gate DENYs | 8+3 | 868db4a |
| manifest_merge.py | merge_manifests_v2: append-only insertion, upgrades, conflict report, never downgrades | 12 | 11dbbbf |
| provenance.py | ProvenanceLedger: links discovery (id+path+sha256 at link time) to source files; fail-closed PROVENANCE_* codes; evaluate() rehashes live | 10 | 4e318fc |
| duplicate_audit.py | read-only classification under RECORD_DUPLICATION_ONLY: duplicate groups (all paths kept), empty files, path conflicts, unhashed_entries, dir_entries, missing_on_disk | 14 | 836919d |

Beyond the integration layer, the governance core spans 60+ modules
(execution broker, receipt signing, ledger store, runtime facade, MCP
governance bridge, human approval flow, replay protection, agent
registry/orchestrator, federation envelope, self-evolution, and more),
all wired into one runner that must print ALL_OMNIA_TESTS_PASSED and
ALL_GOVERNANCE_CHECKS_PASSED at every accepted commit.

## 3. Data layer: ~/uaee_inventory (append-only, outside the repo)

| Artifact | Content |
|---|---|
| manifest_20261226T092242.jsonl | base manifest, 35,101 entries |
| manifest_giants_20261226T103940.jsonl | 29 giant files, size+rehash verified |
| manifest_backfill2_20261226T134526.jsonl | 53,916 paths (uaee-wallet-research + wallet_audit) |
| manifest_backfill3_20261226T140334.jsonl | 10 policy-sensitive files, classified |
| manifest_merged3_20261226T140342.jsonl | merged reference: 89,027 entries, conflicts: [] |
| provenance_links_20261226T142230.jsonl | 2 live provenance links (1 SUPPORTED, 1 fail-closed UNKNOWN) |
| duplicate_report_20261226T144246.json | first condition-5 receipt (20-dir finding) |

Rule: these files are never rewritten or deleted; every new fact is a
new file. Git history and evidence history are both non-negotiable.

## 4. The five-condition integration audit (framework)

1. Source discovery — every UAEE file on disk is known. Receipt:
   CONDITION_1_FULLY_VERIFIED (10/10 policy files classified,
   0 UAEE files uncovered).
2. Extraction coverage — every covered file is hashed. Receipt:
   backfill2 53,916 in 114.4s; remerge to 89,027.
3. Evidence coverage — claim anchors exist under the manifest.
   Receipt: 32 anchors incl. historical_claim_ledger.tsv (260,598 B)
   all IN_MANIFEST.
4. Provenance — discoveries link to sources with hashes at link
   time. Receipt: PROVENANCE_LIVE_OK (E1 SUPPORTED 3/3; E2 UNKNOWN,
   sensitive source, gate DENYs).
5. Duplicate/missing classification — record duplication is NOT
   discovery duplication. Receipt: LIVE_94K_OK (89,027 records in
   42.4s; 4,072 groups; 16,088 files; 73.35 MB wasted; 226 empty;
   0 path conflicts; 20 unhashed = 20 on-disk directories).

Status: 5/5 VERIFIED. No corrections (merges, deletions) are performed
by policy; classification only.

## 5. Epistemic chain and fail-closed policy catalog

Chain: UNKNOWN -> OBSERVED -> SUPPORTED -> VERIFIED -> AUTHORIZED ->
EXECUTED -> RECORDED -> AUDITED. Status rises only with evidence.

Fail-closed codes, by component:
- duplicate_audit: MANIFEST_MISSING, MANIFEST_BAD_JSON:n,
  MANIFEST_ENTRY_BAD:n (non-dict or pathless record),
  MANIFEST_EMPTY. A path-bearing record without sha256 is NOT
  corruption: unhashed_entries, never classified.
- provenance: PROVENANCE_DUPLICATE_ID, PROVENANCE_DISCOVERY_MISSING,
  PROVENANCE_ID_UNKNOWN, PROVENANCE_SOURCE_NOT_IN_MANIFEST,
  PROVENANCE_SOURCE_EMPTY, PROVENANCE_SOURCES_UNVERIFIED,
  PROVENANCE_DISCOVERY_UNVERIFIED (-> DISCOVERY_CHANGED).
- evidence_bridge: EXCLUDED_* classes never hashed live; status
  UNKNOWN; SHARED_EVIDENCE entry requires explicit human approval.
- delivery protocol: every file arrives as .new, gated by
  sha256sum -c before mv; CHECKSUM_MISMATCH aborts mv, commit,
  everything.

Keys: Ed25519 device signer (PyNaCl 1.6.2), keys only from env or
0600 files, never printed. Rotation receipted 10/10 (94E).

## 6. Phase timeline (94-chain, newest last)

| Phase | Commit | What closed |
|---|---|---|
| 94E / 94E-fix | 518477e | Ed25519 live, length guard, assert fix, 5 tests |
| 94G | (inv) | giants backfill 29, SPOT_REHASH 3/3 |
| 94H | 8b6050b | merge v1, giant verify SUPPORTED |
| 94H2 | 11dbbbf | merge v2 append-only (found v1 never appended new paths) |
| 94G2 | (inv) | backfill2 53,916; DIRECT_REHASH 8/8 outside bridge |
| 94G3 | 868db4a | 10 policy-sensitive names: hashed but EXCLUDED_SENSITIVE |
| 94J | 4e318fc | provenance ledger + 2 live links |
| 94K | c8d7082 | duplicate classification v1, 10 tests |
| 94K-fix | c82aeb8 | tolerant loader (unhashed_entries), 13 tests |
| runner repair | 666cf96 | substring-token patch fixed; test_provenance into runner |
| 94K-fix2 | 836919d | exists-based missing policy, dir_entries, 14 tests |
| docs | b3a78c1 | Technical Due Diligence (competitive, final) |

Pre-94 background: phases 90-93 closed earlier (chain
UNKNOWN->...->AUDITED, receipts, allowlist, governance report).

## 7. Hard-lessons ledger (each one cost a live incident)

1. Transcribe delivery chunks from disk, never from memory.
2. CHECKSUM_MISMATCH -> never mv, never commit (proven twice benign).
3. The .new rule keeps half-delivered files out of git.
4. Self-referential manifests need an explicit policy (self-hash
   cannot cover itself).
5. Never mix os.path.join with Path.glob (AttributeError, 94J v1).
6. The bridge deliberately gives UNKNOWN on third-party paths —
   verify hash OUTSIDE the bridge for coverage, not through it.
7. sh scripts/backup_bundle.sh without sh = Permission denied; three
   incidents -> alias `git bundlebackup` is now the protocol.
8. merge v1 only upgraded, never appended; v2 fixed (94H2).
9. Fail-closed means "do not classify silently and report", not
   "crash on heterogeneous data" (94K-fix).
10. Token patches must respect word boundaries — test_provenance is a
    prefix of test_provenance_lineage (runner repair).
11. Absence is measured by exists, not isfile — directories exist
    (94K-fix2).
12. A commit message must never contain numbers without a live
    receipt; 836919d's message asserted the rerun before it ran —
    flagged in the record, receipt pending (LIVE3).
13. Long git output must bypass the pager (GIT_PAGER=cat) — a diff
    once hijacked the terminal via less and generated debris.
14. Every block starts with a cd guard; a $HOME run wrote nothing,
    and the sha gates correctly refused (fail-closed held).

## 8. Coverage and honest percentages

- Five-condition integration audit: 5/5 VERIFIED.
- Evidence/integration support overall: ~90%+.
- Federation: ~45% [D] (phase 95).
- Generation: ~60% [D] (phase 96).
- External attestation (Sigstore/Rekor-class): NOT_ESTABLISHED [D].
- Independent third-party audit of OMNIA itself: NOT_ESTABLISHED.
- Production readiness: NOT_ESTABLISHED.
- Provenance ledger population: 2 of 32 anchors [I].

## 9. Next

1. LIVE3 receipt for the existence-corrected rerun (pending).
2. Provenance population for the remaining 30 of 32 anchors
   (mechanical, receipted, append-only).
3. Phase 95 — federation of evidence across devices.
4. Phase 96 — generation; phase 97 — multi-agent demo.
5. Independent third-party verification of this repository.
## 10. Errata (2026-12-26, appended after commit 53c4f0d)

1. LIVE3 receipt received: duplicate_report_20261226T153046.json
   (missing_on_disk=[], dir_entries=20, unhashed_entries=20,
   files=89027, duplicate_groups=4072, path_conflicts=[]). The
   corrected-policy claim in commit 836919d's message is now
   VERIFIED, not intended. Section 9 item 1 is closed.
2. Anchor recount: the figure "32 anchors" in sections 4 and 8 is
   UNTRACED (bash history, uaee_historical_recovery and filesystem
   search all exhausted 2026-12-26; no artifact defines it). Anchor
   sets were redefined mechanically from historical_claim_ledger.tsv
   (sha256 cd201f566defa6c66e91fa0788e950de6a6c76b788af17dfc82911b7f19597da,
   1338 rows; hash matches the D-CLAIM-LEDGER-001 discovery link):
   A every distinct file = 68; B files with >=1 CLAIM row = 43;
   C files with >=1 VERIFIED/SUPPORTED row = 36; D CLAIM or
   DISCOVERY = 59. Receipt: ~/uaee_inventory/
   anchor_definitions_20261226T191924.json (sha256
   d02885902efeaa03aa3d42ab68d77c4fc92ca6ff398d59e167449052f1464cee),
   append-only. Primary set: B (43). Provenance population target is
   43 anchors, 2 linked so far.
3. Differentiator 6 of TDD section 6 ("Platform-independent
   verification") is downgraded from unique to "one of the
   few": Apeiris (apeiris.ai, checked 2026-12-26) also pins
   every artifact by SHA-256 in an Ed25519-signed manifest and
   ships an independent in-browser/out-of-band verifier for
   its own machine-readable corpus (CC BY 4.0). UAEE's
   residual distinction on this axis is applying
   out-of-platform rehash to historical forensic evidence,
   which Apeiris does not do. Full study:
   docs/COMPETITIVE_STUDY_UAEE_20261226.md (Phase 94N).
4. Provenance population complete (Phase 94M): all 130
   (snapshot, file) CLAIM pairs were linked via
   ProvenanceLedger.link() - 260 links total, both recovery
   roots (primary uaee-project; EVIDENCE_PACKAGE duplicate
   records). Source of every link is
   historical_claim_ledger.tsv (classified EVIDENCE,
   in-manifest). Receipt:
   ~/uaee_inventory/provenance_links_94M_20261226T200055.jsonl
   (sha256 174d2492ee4ef43de0cd99cd344ace8dc6a597c73a379d0799b34236f731af1f,
   260 lines, mode 0600, append-only). Sample live evaluate()
   on 3 ids (first/middle/last): SUPPORTED 3/3. Item 2's
   "2 linked so far" is superseded by this receipt.
5. Full live re-evaluation sweep (Phase 94P): all 260 links
   evaluated - SUPPORTED 260/260, zero UNKNOWN, zero
   DISCOVERY_CHANGED. Receipt:
   ~/uaee_inventory/evaluate_sweep_94P_20261226T201228.json
   (sha256 c2c61d39bdd724fdb3e09ad163714eaf27f9e2e41bc7a0c3a2fe422feae2a965,
   313 B, mode 0600), pre-gated against the 94M links file
   (174d2492...). Condition 4 coverage is now
   complete-population, not sample-based.
6. Federation implemented and executed (Phase 95): two simulated
   nodes exchanging ONLY hash-bearing manifest files (decision T).
   Node A = manifest_merged3 (89,027 entries); node B = an
   independently built manifest over the EVIDENCE_PACKAGE
   forensic recovery root: 371 entries, every file live-hashed
   (node_b_manifest_95_20261226T202611.jsonl, 126,118 B,
   sha256 c476328481e181060a1ebd99416d38bece2e5b5ae2786c9e1e27f7c5d4e9b168).
   Result: perfect overlap - all 371 node B paths already present
   in node A with identical hashes (appended 0, upgraded 0,
   conflicts 0): an independent cross-validation of 371/371
   hashes between two manifests built at different times by
   different code paths. The conflict ledger was written even
   with zero lines (conflict_ledger_95_20261226T202611.jsonl,
   0 B, sha256 e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855,
   the empty-input hash) so "no conflict" is itself a receipt.
   Decision C: conflicts are never silently resolved - node A's
   version would stay with a CONFLICT note, both hashes go to
   the ledger, resolution = explicit human decision. Decision M:
   the federal manifest is a new append-only file produced by
   the existing merge_manifests_v2
   (federal_manifest_95_20261226T202611.jsonl, 25,493,407 B,
   sha256 5af4d4a74fdb3d8209ca2a19bc577c9fcb2ec3d6e15dbaad61ff11999454ec2b).
   All three outputs 0600 in ~/uaee_inventory/. Code:
   omnia_dev_engine/integration/federation.py +
   tests/test_federation.py (commit 9803899); 5 federation tests
   passed on-device (pytest, 2026-12-26).
7. One-command productization (Phase 96, commit 052ee45): a two-mode
   installer (install_omnia.sh wrapping setup_omnia.py) was added and
   executed on-device. Default mode: full pytest (770 passed, 13
   subtests in ~105s) plus a synthetic end-to-end epistemic demo
   (manifest build -> UNKNOWN -> live rehash -> SUPPORTED ->
   authorization gate DENY/DENY/ALLOW -> two-node federation:
   appended 1, conflicts []). --full-audit re-ran the 260-link live
   sweep through the productization path itself: AUDIT
   {'SUPPORTED': 260} (third full-population run, after 94P; receipt
   evaluate_sweep_96_20261226T204551.json, 227 B, 0600, sha256
   ad3a89591b27bf8b0de2a74a03536222f60e5060e7118e8280e36efca034613f).
   Setup receipts (0600): omnia_setup_receipt_20261226T204216.json,
   436 B, sha256
   b5b86fdeda5a5a496bd2ee7cd30006c23c89f08f0ed9622a77c2d97564e6c749;
   omnia_setup_receipt_20261226T204405.json, 604 B, sha256
   3d77855206f9bee1d7e6acfd4eced7e1d17638b497ce776ed69a10cb0d27002f.
   Fail-closed paths verified live in sandbox (SETUP_FAIL:
   PYTEST_FAILED; AUDIT_DATA_MISSING). Docs: ONBOARDING_20261226.md.
   Release: annotated tags omnia-v0.5.5-95-final @ 2f250a2 (tag
   object 880d4d55) and omnia-v0.6-phase96 (tag object efd8a219);
   bundle omnia-backup-20261226-204552.bundle carries 4 refs. Roadmap
   exit gate R3 (productization) is thereby met.
