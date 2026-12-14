# چک‌لیست دروازه‌های راستی‌آزمایی مستقل خارجی — لایه پنجم (5_External_Intelligence)

- **زمان ثبت (UTC):** 2026-12-09T18:02:44.957928+00:00
- **مسیر ایزوله:** `omnia_dev_engine/trust_core_v1`
- **بسته مرجع:** `/data/data/com.termux/files/home/omnia_checkpoints/OMNIA_TRUST_CORE_V1_PHASES_0_28_20261209T175712Z.tar.gz`
- **SHA-256 بسته مرجع:** `838bc41da452ec09bbc1b856ef9e69e9740e0d734fdb769a8216f6f4c130525d`
- **وضعیت تأیید (`VERIFIED`):** `False`
- **حالت معرفتی:** `UNKNOWN_UNLESS_EXTERNALLY_ATTESTED`

## قواعد منع مطلق
- ممنوعیت خودتأییدی یا اعتباربخشی درونی به‌جای گواهی خارجی.
- ممنوعیت استفاده از اجماع چند مدل به‌عنوان راستی‌آزمایی.
- عدم تغییر فایل‌ها و دیتابیس‌های قدیمی (`Trust Core` و `oadp_live`).

## دروازه‌های راستی‌آزمایی مستقل خارجی
### EXT-GATE-01: اتستیشن مستقل دایجست و یکپارچگی رمزنگارانه (`Independent Cryptographic & Digest Attestation`)
- **الزام:** یک مرجع یا محیط ارزیابی مستقل خارجی، هش SHA-256 بسته checkpoint و فایل‌های کلیدی را بازتولید و امضا کند.
- **وضعیت فعلی:** `PENDING_EXTERNAL_ATTESTATION`
- **verified:** `False`

### EXT-GATE-02: بازتولید مستقل آزمون‌های منفی و سناریوهای خصمانه (`Adversarial & Negative Test Replication`)
- **الزام:** سناریوهای جعل، داده کهنه، تناقض زمانی و نقض سیاست Default-Deny در یک محیط ایزولهٔ مستقل اجرا و راستی‌آزمایی شوند.
- **وضعیت فعلی:** `PENDING_EXTERNAL_ATTESTATION`
- **verified:** `False`

### EXT-GATE-03: راستی‌آزمایی زنجیره شواهد بدون خودارجاعی یا اجماع مدل‌ها (`Non-Self-Referential Audit Trail Verification`)
- **الزام:** گراف تبارشناسی و رسیدها بدون اتکا به تأیید خودکار مدل یا اجماع همتا، توسط ناظر یا ابزار مستقل بررسی شوند.
- **وضعیت فعلی:** `PENDING_EXTERNAL_ATTESTATION`
- **verified:** `False`

### EXT-GATE-04: ممیزی تداوم بین‌جلسه‌ای و انحراف در افق زمانی بلند (`Cross-Session & Long-Horizon Drift Audit`)
- **الزام:** پایداری وضعیت، جلوگیری از نشت حالت بین‌جلسه‌ای و رفتار در افق زمانی بلند با داده‌های آزمون خارجی سنجیده شود.
- **وضعیت فعلی:** `PENDING_EXTERNAL_ATTESTATION`
- **verified:** `False`

### EXT-GATE-05: امضای رسمی خارجی و ضابطه ارتقای وضعیت از UNKNOWN (`External Sign-Off & Epistemic Promotion Rule`)
- **الزام:** صرفاً پس از ثبت گواهی امضاشده خارجی برای دروازه‌های مرتبط، امکان تغییر وضعیت مؤلفهٔ گواهی‌شده بررسی شود؛ بدون گواهی خارجی، مقدار verified همواره False است.
- **وضعیت فعلی:** `PENDING_EXTERNAL_ATTESTATION`
- **verified:** `False`

