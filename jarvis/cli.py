import argparse
from pathlib import Path
from jarvis.core.orchestrator import Orchestrator
from jarvis.memory.store import MemoryStore
from jarvis.agents.registry import AgentRegistry
from jarvis.agents.workflow import MultiAgentWorkflow

def main():
    parser = argparse.ArgumentParser(description="JARVIS Infinity local core")
    parser.add_argument("--health", action="store_true")
    parser.add_argument("--list-agents", action="store_true")
    parser.add_argument("--demo-multi-agent", metavar="OBJECTIVE")
    args = parser.parse_args()
    base = Path(__file__).resolve().parent.parent
    data = base / "data"
    data.mkdir(exist_ok=True)
    store = MemoryStore(data / "jarvis.db")
    if args.health:
        print("JARVIS_STATUS=READY")
        print("DATABASE=OK")
        print("WORKSPACE=", data / "workspace")
        print("AGENT_RUNTIME=LOCAL_DETERMINISTIC_DEMO")
        print("REMOTE_BRIDGE=NOT_IMPLEMENTED")
        print("LIVE_MODEL_PROVIDERS=NOT_IMPLEMENTED")
        return 0
    if args.list_agents:
        for agent in AgentRegistry().list_agents():
            print(f"{agent.agent_id}: {agent.role} — {agent.description}")
        return 0
    if args.demo_multi_agent is not None:
        from jarvis.core.audit import AuditLog
        audit = AuditLog(data / "logs" / "audit.jsonl")
        result = MultiAgentWorkflow(audit).run(args.demo_multi_agent)
        print("WORKFLOW_STATUS=" + result["status"])
        print("RUNTIME=" + result["runtime"])
        for item in result["agents"]:
            print(f"\\n[{item['agent_id']}] {item['status']}\\n{item['output']}")
        return 0
    orch = Orchestrator(store, data)
    print("JARVIS ∞ v0.3 — برای خروج بنویسید exit")
    while True:
        try:
            goal = input("هدف> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if goal.lower() in {"exit", "quit", "خروج"}:
            break
        if not goal:
            continue
        result = orch.run_task(goal)
        print(f"[{result['status']}] {result['summary']}")
        if result.get("task_id"):
            print("TASK_ID=", result["task_id"])
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
