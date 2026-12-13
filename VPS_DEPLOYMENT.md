# تشغيل إشعارات طلبات MEMO على واتساب

عند إتمام الشراء يسجّل الموقع إشعارًا مستقلًا لكل حساب إداري مؤهل. ترسل خدمة `notifications` رسالة خاصة لكل عضو عبر Evolution. لا يرسل الموقع رسائل تلقائية للعميل ولا يعالج ردود واتساب. يفتح رابط المراسلة محادثة العميل لتكتب له بنفسك. يتطلب رابط الإدارة تسجيل الدخول بحساب له صلاحية إدارة الطلبات.

## ١. جهّز حساب الإرسال وحسابات الفريق

- اربط حسابًا واحدًا للإرسال. يحتاج كل أدمن مستلم إلى حساب مستقل في لوحة المتجر ورقم واتساب خاص به. يكفي حفظ الرقم مرة واحدة في لوحة الإدارة بعد التحديث.
- اربط **واتساب المتجر المرسل** بمسح QR. يُفضّل رقم مستقل حتى تصلك رسالة واردة على هاتفك. إذا استعملت الحساب نفسه فقد تظهر في محادثة نفسك دون تنبيه صوتي. اختبر ذلك والهاتف مقفل.
- يتجاهل الموقع أي رقم أدمن قديم في `.env`. لا يقرأ أرقام عناوين الشحن أو رابط الدعم العام لاختيار المستلمين.

## ٢. جهّز ملف السيرفر

من مجلد المشروع على الـVPS بعد رفع الكود، احتفظ بنسخة احتياطية من قاعدة المتجر والوسائط وملف الإعدادات في مكان خاص خارج مجلد المشروع. إذا كان الإنتاج ما زال على SQLite فاتبع [دليل النقل إلى PostgreSQL](POSTGRESQL_MIGRATION.md) أولًا. للتثبيت الجديد فقط، ابدأ بملف المثال واضبط بيانات PostgreSQL و`SECRET_KEY` والدومين.

```bash
test -f .env || cp .env.example .env
chmod 600 .env
openssl rand -hex 32
openssl rand -hex 32
nano .env
```

عدّل القيم الحالية دون تكرارها. ضع ناتجًا مختلفًا من الأمرين في كل خانة سرية فارغة. إذا سبق إعداد قاعدة Evolution فاحتفظ بكلمة مرورها الحالية. احتفظ أيضًا بمفتاح Evolution واسم الجلسة إذا كنت تعيد استخدام جلسة مُعدّة للمتجر.

```dotenv
PUBLIC_ORIGIN=https://memo-eg.io
COMPOSE_PROFILES=whatsapp
EVOLUTION_API_URL=http://evolution:8080
EVOLUTION_INSTANCE=memo-store
EVOLUTION_API_KEY=
EVOLUTION_DB_PASSWORD=
EVOLUTION_IMAGE=evoapicloud/evolution-api:v2.3.8
EVOLUTION_BIND_IP=127.0.0.1
EVOLUTION_PORT=8080
EVOLUTION_HTTP_TIMEOUT=15
```

استخدم دومين المتجر الحقيقي في `PUBLIC_ORIGIN` حتى تفتح روابط المنتجات والطلبات. راجع `ALLOWED_HOSTS` و`CSRF_TRUSTED_ORIGINS` عند تغيير الدومين. يظل `EVOLUTION_API_URL` داخليًا. لا تفتح منفذ 8080 للإنترنت ولا تنشر ملف الأسرار أو صورة QR.

لا تحتاج إلى توكن Meta أو قالب رسائل أو webhook. الإعدادات السابقة لتأكيد الطلب مع العميل لا تتحكم في المستلم. أوقف أي webhook قديم داخل جلسة Evolution المعاد استخدامها وألغِ اشتراكات Meta القديمة الخاصة بهذا التكامل إن وجدت.

## ٣. شغّل الموقع وEvolution

أوقف عامل الإشعارات القديم أولًا عند التحديث. سجّل أرقام الفريق فور تشغيل النسخة الجديدة. تُحدّد قائمة المستلمين وقت إنشاء الطلب، فلا تُرسل الطلبات السابقة إلى عضو انضم لاحقًا. راجع الطلبات الواردة خلال الإعداد من لوحة الإدارة.

```bash
docker compose stop notifications
docker compose config --quiet
docker compose up -d --build web nginx evolution
docker compose ps
```

يشغّل `web` ترحيلات قاعدة البيانات تلقائيًا. انتظر حتى تصبح الخدمات سليمة، بما فيها `evolution-postgres` و`evolution-redis`. لو لم تظهر خدمات Evolution، تأكد من `COMPOSE_PROFILES=whatsapp` في ملف السيرفر. لعرض سجل التشغيل محليًا استخدم `docker compose logs --tail=60 web evolution`، واحتفظ بالسجلات خاصة.

## ٤. سجّل أرقام الفريق واربط واتساب المتجر

1. سجّل الدخول بالمدير الرئيسي، وافتح **فريق العمل ← مديرو الطلبات فقط** في `/dashboard/team/?admins=1`.
2. اضغط **إضافة رقم الهاتف** بجوار اسم كل أدمن. أدخل رقمًا مصريًا أو دوليًا دون مسافات ثم احفظ. يمكنك أيضًا فتح **المستخدمون** في `/django-admin/auth/user/` وتعديل **رقم الهاتف (واتساب الطلبات)** في الحساب نفسه.
3. إذا لم يظهر عضو في القائمة المصفّاة، افتح **كل المستخدمين ← عرض وتعديل** وتحقق من نشاط الحساب وصلاحية استخدام لوحة التحكم. المدير الرئيسي يملك الصلاحية تلقائيًا. تتيح هذه الصلاحية الوصول إلى بيانات المتجر، فخصّصها لأعضاء الإدارة المخوّلين فقط. تسجيل رقم الهاتف وحده لا يمنح صلاحيات.
4. راجع آخر أربعة أرقام وحالة الإشعارات بجوار كل عضو في قائمة الفريق. لا يمكن تسجيل الرقم نفسه على حسابين. لا يحتاج المستلمون إلى مسح QR.

استخدم نافذة SSH داكنة وكبيرة، ونفّذ الأمر التالي من مجلد المشروع.

```bash
docker compose exec web python manage.py admin_whatsapp --qr
```

ينشئ الأمر جلسة `memo-store` عند الحاجة. افتح واتساب على **هاتف المرسل** ثم **الأجهزة المرتبطة ← ربط جهاز** وامسح الرمز. إذا انتهت صلاحيته أعد تنفيذ الأمر. إذا رأيت `Connection open` فالجلسة متصلة بالفعل.

إذا تعذّرت قراءة الرمز، افتح نفق SSH من جهازك الشخصي واتركه يعمل.

```bash
ssh -N -L 18080:127.0.0.1:8080 YOUR_SSH_USER@YOUR_SERVER
```

افتح `http://127.0.0.1:18080/manager` على جهازك. أدخل `http://127.0.0.1:18080` كعنوان API ومفتاح `EVOLUTION_API_KEY` من السيرفر. افتح جلسة المتجر وامسح QR من هناك.

## ٥. اختبر الاستلام ثم فعّل التنبيهات

```bash
docker compose exec web python manage.py admin_whatsapp
docker compose exec web python manage.py admin_whatsapp --test
```

راجع أسماء الحسابات وآخر أربعة أرقام لكل مستلم في مخرجات الأمر الأول. يرسل الأمر الثاني رسالة تجريبية منفصلة لكل مستلم دون بيانات عملاء. قبول Evolution للرسالة لا يضمن وصولها للهاتف. بعد أن تتأكد من وصولها إلى الفريق، نفّذ الآتي.

```bash
docker compose up -d --build --no-deps notifications
docker compose ps
docker compose logs --tail=40 notifications
```

يفحص العامل الطابور كل ثانيتين عند الخمول. في حال فشل الإرسال يحاول بعد دقيقة ثم يزيد المدة تدريجيًا حتى ساعة. لا تُرسل رسائل التأكيد القديمة ولا إشعارات الطلبات الملغاة أو المرتجعة. تبقى حالة الطلب بانتظار تأكيد الإدارة. راقب حالة إشعار واتساب داخل صفحة الطلب. عند انقطاع الاتصال بعد قبول الرسالة وقبل وصول الرد للسيرفر قد يتكرر الإشعار، فراجع رقم الطلب.

## التشغيل اللاحق

- عند انقطاع الربط، أعد أمر `--qr` ثم `--test`. لا تحتاج إلى إعادة الربط بعد كل تشغيل ما دامت الجلسة محفوظة.
- لتعديل الرقم أو إيقاف إشعارات عضو، غيّر خانة واتساب في حسابه أو امسحها واحفظ. يسري التغيير دون إعادة تشغيل. قبل كل محاولة يراجع العامل صلاحية الحساب وحالته ويستخدم رقمه الحالي.
- تعرض صفحة الطلب حالة الإرسال لكل مستلم. إذا فشل الإرسال لعضو واحد، يُعاد إرسال إشعاره فقط دون تكرار الرسائل الناجحة.
- احتفظ بنسخ احتياطية خاصة من `memo_postgres_data` و`memo_media_data` و`memo_evolution_postgres_data` و`memo_evolution_redis_data` و`memo_evolution_instances`. تجنّب `docker compose down -v` لأنه يحذف البيانات الدائمة.

## عند ظهور Not allowed by CORS

يفحص Evolution 2.3.8 ترويسة `Origin` حتى في طلبات السيرفر. يمكن أن يعيد `curl` العادي خطأ 500 رغم عمل الخدمة. اختبر من داخل حاوية الموقع دون طباعة المفتاح أو بيانات الجلسات.

```bash
docker compose exec web python manage.py shell -c "from apps.orders.whatsapp.services import EvolutionAPIClient; EvolutionAPIClient()._get('instance/fetchInstances', include_instance=False); print('Evolution API OK')"
```

تستخدم حاويتا الموقع والإشعارات العنوان `http://web:8000` في ترويسة `Origin`. يرسل فحص Docker العنوان `http://127.0.0.1:8080` مع مفتاح الخدمة. يجب أن تظل القيمتان في `CORS_ORIGIN`. لن يكفي أمر `restart` لتطبيق تعديلات ملف Compose أو بناء كود Python الجديد. بعد رفع `docker-compose.yml` و`apps/orders/whatsapp/services.py` في مساريهما وتشغيل قواعد البيانات وRedis، نفّذ الآتي.

```bash
docker compose --profile whatsapp up -d --no-deps --wait evolution
docker compose up -d --build --wait web nginx notifications
docker compose exec web python manage.py admin_whatsapp --qr
```

## استعادة المتجر عند ظهور 502 بعد تحديث التطبيق

عند ظهور `connect() failed (111: Connection refused) while connecting to upstream` راجع اتصال Nginx بحاوية `web`. قد تحتفظ حاوية Nginx قديمة بعنوان سابق للتطبيق. تأكد من رفع ملف `nginx/default.conf` الحالي. إذا كان `docker compose up` يعمل في الواجهة، اتركه يعمل وافتح جلسة SSH ثانية. نفّذ من مجلد المشروع مع بقاء التطبيق وقاعدة البيانات قيد التشغيل.

```bash
docker compose exec -T web curl -sS -o /dev/null -w 'Django HTTP %{http_code}\n' -H 'Host: memo-eg.io' -H 'X-Forwarded-Proto: https' http://web:8000/
docker compose up -d --no-deps --force-recreate nginx
curl -sS -o /dev/null -w 'Nginx HTTP %{http_code}\n' -H 'Host: memo-eg.io' -H 'X-Forwarded-Proto: https' http://127.0.0.1:8001/
curl -sS -o /dev/null -w 'Public HTTP %{http_code}\n' https://memo-eg.io/
```

استبدل الدومين والمنفذ إذا تغيرا. المتوقع أن تُرجع الاختبارات الثلاثة `200`. إذا فشل الأول راجع `docker compose logs --tail=60 web`. إذا نجح الأول وفشل الثاني فراجع `docker compose logs --tail=20 nginx` ونتيجة `docker compose exec -T nginx nginx -T` محليًا. إذا فشل الاختبار العام فقط، افحص إعدادات الوكيل الرئيسي على الخادم.
