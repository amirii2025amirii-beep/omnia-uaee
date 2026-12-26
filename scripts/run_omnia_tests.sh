#!/data/data/com.termux/files/usr/bin/bash
set -u
cd "$HOME/JARVIS_INFINITY/jarvis-infinity-v0.5-OMNIA" || exit 1
LOGDIR="${TMPDIR:-$HOME}"
MODULES="test_execution_broker test_receipt_signing test_ledger_store test_runtime_facade test_mcp_governance_bridge test_human_approval_flow test_local_executor test_replay_protection test_policy_persistence test_governance_report test_model_provider test_model_gateway test_response_evaluator test_evaluation_ledger test_contradiction_detector test_independent_validator test_dynamic_allowlist test_http_tools test_autopilot test_response_adapter test_ledger_rehydration test_response_diagnostics test_http_envelope test_chain_integrity test_evidence_graph test_claim_conflict_scanner test_collective_memory test_memory_links test_mission_memory test_agent_registry test_task_registry test_agent_orchestrator test_temporal_freshness test_provenance_lineage test_provenance test_duplicate_audit test_dependency_graph test_plan_schema test_governed_planner test_plan_executor test_model_fallback test_workflow_engine test_replanner test_pipeline test_parallel_executor test_independent_attestator test_federation_envelope test_governance_proxy test_self_evolution test_self_evolution_runner test_federation_self_evolution test_compensation test_approval_identity test_compensation_real test_evolution_memory test_federation_transport test_frontier_director test_progress_ledger test_cycle_engine test_approval_ceremony test_key_rotation test_evidence_bridge test_evidence_bridge_policy test_manifest_merge"
FAILED=0
for t in $MODULES; do
  echo "=== $t ==="
  if python3 -m unittest discover -s tests -p "$t.py" > "$LOGDIR/omnia_${t}.log" 2>&1; then
    tail -3 "$LOGDIR/omnia_${t}.log"
  else
    echo "TESTS_FAILED_IN:$t"
    tail -25 "$LOGDIR/omnia_${t}.log"
    FAILED=1
    break
  fi
done
[ "$FAILED" -eq 0 ] || exit 1
./scripts/run_governance_checks.sh || { echo "GOV_FAILED"; exit 1; }
echo "ALL_OMNIA_TESTS_PASSED"
