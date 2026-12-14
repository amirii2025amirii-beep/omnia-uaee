#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

export PYTHONPATH="${REPO_ROOT}${PYTHONPATH:+:${PYTHONPATH}}"

python3 tests/test_demo_governed_flow_output.py
python3 tests/test_lineage_auth_execution_binding.py
python3 tests/test_coordinator_external_attestation.py
python3 tests/test_live_external_execution_guard.py
python3 tests/test_attestation_policy_auth_flow.py
python3 scripts/verify_new_layers.py
python3 -m unittest discover -s omnia_dev_engine/trust_core_v1/tests -p "test_phase*.py"

echo "ALL_GOVERNANCE_CHECKS_PASSED"
