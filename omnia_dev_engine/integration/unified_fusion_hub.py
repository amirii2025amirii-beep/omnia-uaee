from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass(frozen=True)
class FusionResult:
    status: str
    capability: str
    output: Any = None
    provenance: tuple[str, ...] = ()
    reason: str = ""


@dataclass
class Capability:
    name: str
    handler: Callable[[Any], Any]
    source: str
    domain: str
    enabled: bool = True


class UnifiedFusionHub:
    """Additive runtime integration layer for OMNIA."""

    BLOCKED_PATHS = ("trust_core_v1", "uaee_vault_isolated")
    TRUST_CORE_ACCESS = "DENY"
    VAULT_ACCESS = "DENY"
    AUTO_PROMOTION = "DISABLED"
    EXECUTION_DEFAULT = "HOLD"
    ATTESTATION_REQUIRED = True

    def __init__(self) -> None:
        self._capabilities: dict[str, Capability] = {}
        self._chains: dict[str, tuple[str, ...]] = {}

    def register(
        self,
        name: str,
        handler: Callable[[Any], Any],
        source: str,
        domain: str,
    ) -> None:
        if not name or not callable(handler):
            raise ValueError("Invalid capability registration")

        if any(path in source.lower() for path in self.BLOCKED_PATHS):
            raise PermissionError("Protected source is not accessible")

        if name in self._capabilities:
            raise ValueError(f"Capability already registered: {name}")

        self._capabilities[name] = Capability(
            name=name,
            handler=handler,
            source=source,
            domain=domain,
        )

    def connect(self, chain_name: str, capabilities: tuple[str, ...]) -> None:
        if not capabilities:
            raise ValueError("Empty integration chain")

        missing = [name for name in capabilities if name not in self._capabilities]
        if missing:
            raise LookupError(f"Unregistered capabilities: {missing}")

        self._chains[chain_name] = capabilities

    def execute(
        self,
        chain_name: str,
        payload: Any,
        *,
        approved: bool = False,
        attested: bool = False,
        policy_gate: Callable[[str], bool] | None = None,
    ) -> FusionResult:
        chain = self._chains.get(chain_name)
        if chain is None:
            return FusionResult("DENIED", chain_name, reason="Unknown chain")

        if not approved or policy_gate is None or not attested:
            return FusionResult(
                "DENIED", chain_name,
                reason="HOLD: human approval, policy gate and external attestation required",
            )

        provenance: list[str] = []
        current = payload

        for name in chain:
            capability = self._capabilities[name]

            if not capability.enabled or not policy_gate(name):
                return FusionResult(
                    "DENIED", name,
                    provenance=tuple(provenance),
                    reason="Capability disabled or policy denied",
                )

            try:
                current = capability.handler(current)
            except Exception as exc:
                return FusionResult(
                    "ERROR", name,
                    provenance=tuple(provenance),
                    reason=type(exc).__name__,
                )

            provenance.append(
                f"{capability.source}:{capability.domain}:{name}"
            )

        return FusionResult(
            "COMPLETED", chain_name,
            output=current,
            provenance=tuple(provenance),
        )


hub = UnifiedFusionHub()
