#!/usr/bin/env bash
# 021 (self-contained): README_FA.md appendix - automation bridge,
# completed bootstrap ladder, Phase 99 governance auditor, backup
# habit, honesty note. Append-only, checksum-gated old->new,
# fail-closed, idempotent. Constants embedded (94N-fix).
F="README_FA.md"
OLD="2ba935a6912074a3341e4a6d1dd58082640b86f38f678a62a67a061fefba111b"
NEW="0b63d9a4f7619e3cb63584f409fef07c681124b166fd7460185280ecc3722ac2"
if grep -q "اتوماسیون و حکمرانی (فازهای ۹۸–۹۹" "$F"; then echo "021_ALREADY_PRESENT"; exit 0; fi
if [ ! -f "$F" ]; then echo "021_README_MISSING_FAIL_STOP"; exit 1; fi
echo "$OLD  $F" | sha256sum -c - >/dev/null 2>&1 || { echo "021_README_PRE_GATE_FAIL_STOP"; exit 1; }
cp "$F" "$F.new" || { echo "021_CP_FAIL"; exit 1; }
cat >> "$F.new" <<'R21INNER'


## پیوست — اتوماسیون و حکمرانی (فازهای ۹۸–۹۹، ۲۰۲۶-۱۲-۲۸)

این بخش الحاقی است؛ متن بالایی دست‌نخورده می‌ماند (append-only).

- پل اتوماسیون: `git pull && bash apply_next.sh` — صف خودکفا در
  `automation/queue/`، یک گام در هر اجرا، گیت checksum، fail-closed،
  idempotent؛ هرگز push نمی‌کند (push تصمِ انسان است).
- نردبان بوت‌استرپ (پله‌های ۱–۴) کامل شد: Repair Agent، Test-Writer،
  Module Builder، Design Drafter — هر پله با زنجیرهٔ
  طراحی ← پیاده‌سازی ← دموی کنترل‌شده ← گیت انسانی ← رسید
  (ROADMAP §۱۲–۱۵).
- همهٔ ابزارها draft-only هستند و هرگز merge نمی‌کنند؛ حکم پیش‌فرض
  `*_PENDING_HUMAN_REVIEW` است و رسیدها 0600.
- فاز ۹۹ — ممیزی حکمرانی: `python tools/governance_audit.py`
  (فقط‌خواندنی): سازگاری APPLIED↔queue، یکپارچگی بخش‌های ROADMAP
  (append-only)، مجوز 0600 همهٔ رسیدها. اولین اجرای روی‌دستگاه:
  AUDIT_OK با صفر یافته (ROADMAP §۱۶).
- پشتیبان‌گیری دوره‌ای: `git bundlebackup`.
- صداقت: سناریوی کمکی است؛ R2 (اعتبارسنجی مستقل ثالث) همچنان باز است.
R21INNER
echo "$NEW  $F.new" | sha256sum -c - >/dev/null 2>&1 || { echo "021_README_POST_GATE_FAIL_NO_MV"; rm -f "$F.new"; exit 1; }
mv "$F.new" "$F"
echo "021_README_OK"
echo "021_APPLIED"
