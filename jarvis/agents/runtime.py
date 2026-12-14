from dataclasses import dataclass
from jarvis.agents.registry import AgentRegistry

@dataclass(frozen=True)
class AgentResult:
    agent_id: str
    status: str
    output: str

class AgentRuntime:
    """Deterministic local demo runtime. It does not call external models."""
    def __init__(self, audit):
        self.registry = AgentRegistry()
        self.audit = audit

    def run(self, agent_id, objective, prior_outputs=()):
        spec = self.registry.get(agent_id)
        if not isinstance(objective, str) or not objective.strip():
            raise ValueError("OBJECTIVE_REQUIRED")
        prior_count = len(tuple(prior_outputs))
        if agent_id == "research":
            output = (
                "پرسش پژوهشی: " + objective[:400] +
                "\\nموارد لازم برای بررسی: منبع، تاریخ، دامنه و شواهد مخالف."
            )
        elif agent_id == "analyst":
            output = (
                "تحلیل ساختاری: هدف دریافت شد؛ ادعاها باید از مشاهدات جدا شوند. "
                f"ورودی‌های قبلی: {prior_count}."
            )
        elif agent_id == "verifier":
            output = (
                "بازبینی: این اجرای محلی صرفاً نمایشی است؛ صحت بیرونی یا واقعیت ادعاها "
                "تأیید نشده و موارد نامعلوم باید UNKNOWN بمانند."
            )
        else:
            raise KeyError("AGENT_NOT_REGISTERED")
        result = AgentResult(agent_id, "COMPLETED", output)
        self.audit.record("agent.completed", agent_id,
                          details={"role": spec.role, "prior_outputs": prior_count,
                                   "runtime": "deterministic_local_demo"})
        return result
