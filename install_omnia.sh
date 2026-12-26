#!/usr/bin/env bash
# Phase 96: one-command OMNIA setup.
# Default: engine self-verification (full pytest suite +
# synthetic end-to-end demo; no UAEE data required).
# Optional: --full-audit re-runs the live provenance sweep,
# only when ~/uaee_inventory exists (fail-closed otherwise).
set -u
cd "$(dirname "$0")" || exit 1
exec python3 setup_omnia.py "$@"
