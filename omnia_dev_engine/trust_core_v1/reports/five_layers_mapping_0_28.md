# نگاشت ماژول‌های OMNIA Trust Core v1 به معماری ۵ لایه‌ای

- **زمان ثبت (UTC):** 2026-12-10T13:07:39.148414+00:00
- **مسیر ایزوله:** `omnia_dev_engine/trust_core_v1`
- **تعداد ماژول‌های کشف‌شده روی دیسک:** 30
- **وضعیت تأیید (`VERIFIED`):** `False`

## 1_Cognitive_Intelligence (7 ماژول)

مدیریت ادعاها، شواهد، اعتبارسنجی زمانی، کشف تناقض و اعتبارسنجی مستقل بدون اتکا به اجماع مدل‌ها.

- `universal_data_model.py`
- `phase0_baseline.py`
- `claim_engine.py`
- `evidence_registry.py`
- `temporal_validator.py`
- `contradiction_detector.py`
- `independent_validator.py`

## 2_Developer_Toolkit (7 ماژول)

ثبت هویت عامل‌ها، وظایف، کنش‌ها و منابع، گراف وابستگی، سیاست‌ها و دروازه‌های مجوز با پیش‌فرض رد (Default-Deny).

- `agent_identity.py`
- `task_registry.py`
- `action_registry.py`
- `source_registry.py`
- `dependency_graph.py`
- `policy_engine.py`
- `authorization_gate.py`

## 3_Evidence_And_Observability (6 ماژول)

زنجیره و گراف تبارشناسی، رسیدهای قابل بازتولید، پایش انحراف در افق بلند، مشاهده‌پذیری و هماهنگی یکپارچه.

- `provenance_engine.py`
- `evidence_graph.py`
- `receipt_generator.py`
- `long_horizon_integrity.py`
- `observability.py`
- `integration_coordinator.py`

## 4_Platform_And_Autonomy (8 ماژول)

گراف دانش، حلقه فرایادگیری، خوشه پژوهش، رجیستری ابزار MCP، مغز سازمانی/شخصی، بنچمارکینگ خودکار، مش هوش و تداوم بین‌جلسه‌ای.

- `knowledge_graph.py`
- `meta_learning_loop.py`
- `research_swarm.py`
- `mcp_tool_registry.py`
- `personal_org_brain.py`
- `autonomous_benchmarking.py`
- `intelligence_mesh.py`
- `cross_session_continuity.py`

## 5_External_Intelligence (0 ماژول)

لایه راستی‌آزمایی و گواهی‌دهی مستقل خارجی؛ بدون اتستیشن خارجی، وضعیت همه مؤلفه‌ها UNKNOWN و verified=False باقی می‌ماند.

- *هنوز ماژول گواهی‌دهی خارجی ثبت نشده است (منتظر اتستیشن مستقل خارجی).*

## Unmapped_Modules (2 ماژول)

ماژول‌های کشف‌شده روی دیسک که هنوز در نگاشت لایه‌ها دسته‌بندی نشده‌اند.

- `attestation_contract_v2.py`
- `external_attestation.py`

