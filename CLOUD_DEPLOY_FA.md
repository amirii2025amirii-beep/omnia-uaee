# JARVIS Infinity v0.4 — Cloud Gateway

این نسخه Gateway شبکه‌ای را آماده می‌کند، اما خودش VPS یا دامنه ایجاد نمی‌کند و هنوز آنلاین نشده است.

## قابلیت‌ها
- `GET /health` عمومی؛ `GET /v1/agents` و `POST /v1/workflow` با Bearer token
- توکن حداقل ۳۲ کاراکتر، مقایسه امن، بدنه حداکثر ۸ KiB و محدودیت نرخ ساده
- workflow ثابت؛ بدون اجرای shell یا کد دلخواه
- ثبت رویداد و SHA-256
- Docker با کاربر غیرریشه، filesystem read-only، حذف capabilityها و Caddy برای TLS

## نیاز استقرار
VPS لینوکسی تحت کنترل خودت، Docker Compose، دامنه با DNS A به IP سرور و دسترسی مدیریتی مجاز لازم است. پورت‌های 80 و 443 را به VPS برسان؛ پورت 8765 را عمومی نکن.

## روی VPS
1. پوشه را به VPS منتقل کن.
2. `.env.example` را به `.env` کپی کن.
3. `JARVIS_DOMAIN` را با دامنه واقعی جایگزین کن.
4. توکن بساز: `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`
5. توکن را فقط در `.env` قرار بده.
6. اجرا: `docker compose up -d --build`
7. بررسی: `curl https://YOUR_DOMAIN/health`

## اتصال Termux پس از استقرار
در Termux:
```bash
export JARVIS_SERVER_URL="https://YOUR_DOMAIN"
export JARVIS_GATEWAY_TOKEN="YOUR_LONG_SECRET"
python -m cloud.termux_client health
python -m cloud.termux_client agents
python -m cloud.termux_client run "بررسی امنیت یک نرم‌افزار"
```
توکن را در چت یا اسکرین‌شات نفرست.

## هنوز انجام نشده
VPS provisioning، دامنه، مدل‌های زنده GPT/Claude/Gemini/DeepSeek، مدیریت چندکاربره، صف، مقیاس‌پذیری و خودترمیمی. Workflow فعلی نمایشی و deterministic است؛ تأیید واقعی مدل/وب انجام نمی‌دهد.
