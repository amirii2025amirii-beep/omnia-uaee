#!/usr/bin/env python3
"""verify_bundle.py - independent, stdlib-only evidence rehash verifier (R2).

Third-party attestation tool: given one or more hash-bearing JSONL
manifests (records: kind/path/size/mtime/sha256) and a copy of the
evidence, recompute every SHA-256 and compare. It imports nothing
from the OMNIA engine on purpose: this is the out-of-platform
verification path of Category U condition (c).

Fail-closed: exit code 0 only when there are zero HASH_MISMATCH,
SIZE_MISMATCH, MISSING and UNREADABLE entries. Null-sha entries are
counted UNVERIFIABLE (UNKNOWN is preserved, never guessed).

Usage:
  python3 verify_bundle.py --manifest M.jsonl [--manifest N.jsonl ...]
      [--root /old/prefix=/new/prefix ...] --out receipt.json

Third-party attestation recipe (roadmap R2):
  1. Get a copy of the evidence corpus and the manifest file(s).
  2. Run this script with a --root mapping to the copy's location.
  3. Run the project's one-command setup (--full-audit) for the
     engine-side 260-link evaluate() sweep.
  4. File this script's receipt plus the setup receipt as the
     attestation report.
"""
import argparse
import hashlib
import json
import os
import sys
import time

VERSION = "R2-1"
FATAL = ("HASH_MISMATCH", "SIZE_MISMATCH", "MISSING", "UNREADABLE")


def iter_records(paths):
    for mp in paths:
        with open(mp, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    yield mp, json.loads(line)


def remap(path, roots):
    for old, new in roots:
        if path.startswith(old):
            return new + path[len(old):]
    return path


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for blk in iter(lambda: fh.read(65536), b""):
            h.update(blk)
    return h.hexdigest()


def verify(manifests, roots, out_path):
    counts = {"MATCHED": 0, "HASH_MISMATCH": 0, "SIZE_MISMATCH": 0,
              "MISSING": 0, "UNREADABLE": 0, "UNVERIFIABLE": 0}
    problems = []
    total = 0
    for mp, rec in iter_records(manifests):
        total += 1
        path = rec.get("path")
        sha = rec.get("sha256")
        size = rec.get("size")
        if not sha:
            counts["UNVERIFIABLE"] += 1
            continue
        local = remap(path, roots)
        if not os.path.exists(local):
            counts["MISSING"] += 1
            problems.append({"path": path, "result": "MISSING"})
            continue
        try:
            got = sha256_file(local)
        except OSError:
            counts["UNREADABLE"] += 1
            problems.append({"path": path, "result": "UNREADABLE"})
            continue
        if got != sha:
            counts["HASH_MISMATCH"] += 1
            problems.append({"path": path, "result": "HASH_MISMATCH",
                             "expected": sha, "actual": got})
            continue
        if size is not None and os.path.getsize(local) != size:
            counts["SIZE_MISMATCH"] += 1
            problems.append({"path": path, "result": "SIZE_MISMATCH"})
            continue
        counts["MATCHED"] += 1
    fatal = sum(counts[k] for k in FATAL)
    receipt = {
        "tool": "verify_bundle.py",
        "version": VERSION,
        "ts": time.strftime("%Y%m%dT%H%M%S"),
        "manifests": [{"path": m, "sha256": sha256_file(m)} for m in manifests],
        "roots": [o + "=" + n for o, n in roots],
        "total_records": total,
        "counts": counts,
        "fatal": fatal,
        "problems": problems,
        "fail_closed_ok": fatal == 0,
    }
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(receipt, fh, indent=1)
        fh.write("\n")
    os.chmod(out_path, 0o600)
    return receipt


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--manifest", action="append", required=True)
    ap.add_argument("--root", action="append", default=[],
                    help="OLD_PREFIX=NEW_PREFIX path relocation")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    roots = []
    for r in args.root:
        if "=" not in r:
            print("BAD_ROOT:", r)
            return 2
        old, new = r.split("=", 1)
        roots.append((old, new))
    for m in args.manifest:
        if not os.path.exists(m):
            print("MANIFEST_MISSING:", m)
            return 2
    receipt = verify(args.manifest, roots, args.out)
    print("COUNTS:", receipt["counts"])
    print("RECEIPT:", os.path.abspath(args.out))
    if receipt["fail_closed_ok"]:
        print("VERIFY_BUNDLE_DONE")
        return 0
    print("VERIFY_BUNDLE_FAIL")
    return 1


if __name__ == "__main__":
    sys.exit(main())
