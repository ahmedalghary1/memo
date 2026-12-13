# MEMO — Premium Arabic Fashion E-commerce

> Production uses PostgreSQL. For existing SQLite deployments, follow [POSTGRESQL_MIGRATION.md](POSTGRESQL_MIGRATION.md) before starting the updated web and notifications services.

متجر Django عربي RTL بواجهة editorial، catalog وvariants حقيقية، session cart، coupons، guest checkout، order snapshots، حسابات، wishlist، ولوحة تشغيل مخصصة بصلاحيات server-side.

## إشعارات واتساب للإدارة

يدخل المدير الرئيسي إلى **فريق العمل** ويسجل رقم واتساب لكل عضو في حسابه. تُرسل إشعارات منفصلة لكل حساب نشط لديه رقم وصلاحية إدارة الطلبات. لا تُحفظ أرقام المستلمين في ملف السيرفر.
تُرسل تفاصيل الطلب الجديد عبر Evolution فقط. يتجاهل العامل رسائل تأكيد العملاء القديمة.
اتبع [دليل تشغيل واتساب على السيرفر](VPS_DEPLOYMENT.md) لربط المرسل واختبار الاستلام.

## التشغيل المحلي

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py optimize_images
python manage.py runserver
```

افتح `http://127.0.0.1:8000/`. بيانات العرض: `memo_owner` / `ChangeMe123!`، وكود الخصم `MEMO10`. غيّر كلمة المرور فور أول دخول.

## التشغيل عبر Docker (على سيرفر Hostinger VPS KVM 2)

تم تجهيز المشروع بحاوية تطبيق وحاوية Nginx مهيأة لخدمة الملفات الثابتة والوسائط، مع إمكانية استضافة مواقع أخرى على نفس السيرفر:

يتضمن `docker-compose.yml` كذلك Evolution API v2.3.8 بواجهة Manager المدمجة، وPostgreSQL وRedis.

1. عند التثبيت لأول مرة فقط، انسخ `.env.example` إلى `.env` واضبط المفاتيح وكلمات المرور. احتفظ بملف السيرفر الحالي عند التحديث.
2. اتبع [خطوات النشر](VPS_DEPLOYMENT.md) لتفعيل واتساب. لتشغيل المتجر وحده بالإعدادات الافتراضية استخدم `docker compose up -d --build`.
3. وجّه Nginx الرئيسي إلى `http://127.0.0.1:8001` وتحقق من الخدمات بأمر `docker compose ps`.

## الإنتاج العادي (بدون Docker)

انسخ `.env.example` إلى `.env` واضبط `SECRET_KEY` و`PUBLIC_ORIGIN` وإعدادات SMTP. يستنتج التطبيق `ALLOWED_HOSTS` و`CSRF_TRUSTED_ORIGINS` وإعدادات HTTPS من `PUBLIC_ORIGIN`. استخدم `config.settings.production`، شغّل `optimize_images` بعد رفع صور جديدة ثم `collectstatic`، وقدّم `/media/` من object storage أو خادم وسائط موثوق. طبقة الدفع في `apps/checkout/services.py` abstraction بلا مفاتيح وهمية.

## التحقق

```powershell
python manage.py check
python manage.py test
python manage.py collectstatic --noinput
```
