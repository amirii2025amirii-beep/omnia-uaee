from __future__ import annotations

import inspect

from omnia_dev_engine.integration.unified_fusion_hub import hub
from omnia_dev_engine.integration import provenance, evidence_bridge, uaee_bridge
from jarvis.security import policy
from jarvis.trust import records, entity_schemas
from jarvis.models import intelligence_fusion, evidence_engine, multi_model_engine


def function_adapter(fn):
    def run(payload):
        if not isinstance(payload, dict):
            raise TypeError("Payload must be a dict")
        return fn(**payload)
    return run


def method_adapter(method_name):
    def run(payload):
        if not isinstance(payload, dict) or "instance" not in payload:
            raise TypeError("A live instance is required")
        instance = payload["instance"]
        args = payload.get("args", {})
        method = getattr(instance, method_name)
        return method(**args)
    return run


MODULES = (
    provenance,
    evidence_bridge,
    uaee_bridge,
    policy,
    records,
    entity_schemas,
    intelligence_fusion,
    evidence_engine,
    multi_model_engine,
)

for module in MODULES:
    for name, obj in inspect.getmembers(module):
        if name.startswith("_"):
            continue

        if inspect.isfunction(obj) and obj.__module__ == module.__name__:
            capability_id = f"{module.__name__}.{name}"
            if capability_id not in hub._capabilities:
                hub.register(
                    capability_id, function_adapter(obj),
                    module.__name__, "integration"
                )

        elif inspect.isclass(obj) and obj.__module__ == module.__name__:
            for method_name, method in inspect.getmembers(obj, inspect.isfunction):
                if method_name.startswith("_"):
                    continue

                capability_id = f"{module.__name__}.{obj.__name__}.{method_name}"
                if capability_id not in hub._capabilities:
                    hub.register(
                        capability_id, method_adapter(method_name),
                        module.__name__, "integration"
                    )

print("FUSION_CONNECTIONS_REGISTERED")
print("CONNECTED_CAPABILITIES", len(hub._capabilities))

from omnia_dev_engine.integration import intelligence_pipeline

_pipeline_id = (
    "omnia_dev_engine.integration.intelligence_pipeline.run_pipeline"
)

if _pipeline_id not in hub._capabilities:
    hub.register(
        name=_pipeline_id,
        handler=lambda payload: intelligence_pipeline.run_pipeline(payload),
        source="omnia_dev_engine.integration.intelligence_pipeline",
        domain="unified_intelligence",
    )

hub.connect("omnia.unified_intelligence", (_pipeline_id,))

print("UNIFIED_INTELLIGENCE_CHAIN_CONNECTED")
