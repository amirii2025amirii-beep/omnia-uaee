from enum import Enum

class Decision(str, Enum):
    ALLOW = "ALLOW"
    DENY = "DENY"
    REQUIRE_APPROVAL = "REQUIRE_APPROVAL"

class PolicyEngine:
    def __init__(self):
        self.rules = {"workspace.read": Decision.ALLOW,
                      "workspace.write": Decision.ALLOW,
                      "shell.execute": Decision.DENY,
                      "device.control": Decision.REQUIRE_APPROVAL,
                      "external.send": Decision.REQUIRE_APPROVAL}
    def evaluate(self, capability):
        return self.rules.get(capability, Decision.DENY)
