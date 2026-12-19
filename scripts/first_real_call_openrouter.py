#!/data/data/com.termux/files/usr/bin/python3
"""First governed real call over OpenRouter (P5). Key only from OMNIA_OPENROUTER_KEY env."""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from omnia_dev_engine.trust_core_v1.model_gateway import GovernedModelGateway
from omnia_dev_engine.trust_core_v1.model_provider import ProviderDescriptor
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

DB = Path.home() / ".omnia" / "first_real_call_openrouter.sqlite3"
DEFAULT_MODEL = "meta-llama/llama-3.3-70b-instruct:free"


def main() -> int:
    if not (os.environ.get("OMNIA_OPENROUTER_KEY") or "").strip():
        print("API_KEY_MISSING:OMNIA_OPENROUTER_KEY", file=sys.stderr)
        return 2
    model = (os.environ.get("OMNIA_OPENROUTER_MODEL") or DEFAULT_MODEL).strip()
    DB.parent.mkdir(parents=True, exist_ok=True)
    rt = GovernedRuntime(db_path=str(DB))
    gw = GovernedModelGateway(runtime=rt)
    gw.register_provider(ProviderDescriptor(
        provider_id="openrouter",
        kind="HTTP_JSON",
        model=model,
        endpoint="https://openrouter.ai/api/v1/chat/completions",
        api_key_env="OMNIA_OPENROUTER_KEY",
    ), allow=True)
    execution_id = f"first-openrouter-{time.strftime('%Y%m%d-%H%M%S')}"
    result = gw.complete(
        execution_id=execution_id,
        subject_id="human-operator",
        provider_id="openrouter",
        prompt="در یک جمله بگو OMNIA چیست.",
    )
    lines = [
        f"EXECUTION_ID: {execution_id}",
        f"PROVIDER: openrouter",
        f"MODEL: {model}",
        f"STATUS: {result['status']}",
    ]
    if result["status"] == "EXECUTED":
        text = (result["output"] or {}).get("text", "")
        lines.append(f"TEXT: {text[:400]}")
    else:
        lines.append(f"ERROR_NOTE: {result['error_note']}")
    audit = rt.audit()
    lines.append(
        f"CHAIN_VALID: {audit['chain_valid']} "
        f"SIGNATURES_VALID: {audit['signatures_valid']} "
        f"RECEIPTS: {audit['receipt_count']}"
    )
    print("\n".join(lines), file=sys.stderr)
    rt.close()
    return 0 if result["status"] == "EXECUTED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
