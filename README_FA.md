# JARVIS ∞ v0.3 — Multi-Agent Local Core

این نسخه روی v0.2 ساخته شده و لایهٔ اولیهٔ عامل‌های چندگانه را اضافه می‌کند.

## نصب/به‌روزرسانی در Termux
این بسته را در پوشه‌ای جداگانه استخراج کنید؛ v0.2 حذف یا بازنویسی نمی‌شود.
سپس:
```bash
cd ~/JARVIS_INFINITY/jarvis-infinity-v0.3
python -m unittest discover -s tests -v
python main.py --health
python main.py --list-agents
python main.py --demo-multi-agent "بررسی یک ادعای امنیتی"
```

## عامل‌ها
- research: تبدیل هدف به پرسش‌های شواهدی
- analyst: ساختاربندی تحلیل و نامعلوم‌ها
- verifier: کنترل دامنه، فرض‌ها و ادعاهای تأییدنشده

## محدودیت‌ها
اجرای عامل‌ها در این نسخه deterministic/local demo است؛ هیچ مدل زنده یا API فراخوانی نمی‌شود.
پل ارتباطی Termux از راه دور، خودترمیمی، اجرای موازی، صدا و QPU هنوز پیاده‌سازی نشده‌اند.
عامل‌ها اجازهٔ اجرای shell یا بارگذاری کد پویا ندارند.

---

## پیوست — OMNIA v0.5 (فاز ۹۶): نصب یک‌فرمانی

این بخش الحاقی است؛ متن بالایی دست‌نخورده می‌ماند (append-only).

نصب و راستی‌آزمایی خودکار (دو حالت):

    bash install_omnia.sh                # کل مجموعه تست‌ها + دموی زنجیرهٔ شواهد
    bash install_omnia.sh --full-audit   # فقط روی دستگاه دارای ~/uaee_inventory

- نصب‌کننده fail-closed است: بدون pytest متوقف می‌شود؛ هر «SETUP_FAIL:<کد>» توقف امن است.
- رسیدها با مجوز 0600 در ~/omnia_setup_receipt_*.json نوشته می‌شوند.
- توضیح کامل: docs/ONBOARDING_20261226.md · نقشهٔ راه: docs/UAEE_ROADMAP_20261226.md · چشم‌انداز: docs/UEI_VISION_20261226.md
- هیچ کلیدی در مخزن ذخیره نمی‌شود؛ کلیدها فقط از env یا فایل 0600.
- تاریخ الحاق: 2026-12-26 (بعد از Phase 96b).
