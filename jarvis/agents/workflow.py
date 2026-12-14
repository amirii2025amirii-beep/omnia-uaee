from jarvis.agents.runtime import AgentRuntime

class MultiAgentWorkflow:
    """Fixed, auditable sequence: research -> analyst -> verifier."""
    ORDER = ("research", "analyst", "verifier")

    def __init__(self, audit):
        self.runtime = AgentRuntime(audit)
        self.audit = audit

    def run(self, objective):
        results = []
        prior = []
        for agent_id in self.ORDER:
            result = self.runtime.run(agent_id, objective, tuple(prior))
            results.append(result)
            prior.append(result.output)
        self.audit.record("workflow.completed", "multi-agent-demo",
                          details={"agents": list(self.ORDER), "count": len(results)})
        return {
            "status": "COMPLETED",
            "runtime": "deterministic_local_demo",
            "agents": [{"agent_id": r.agent_id, "status": r.status, "output": r.output}
                       for r in results],
        }
