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
