# تغيير رقم واتساب المرسل لإشعارات طلبات MEMO

نفّذ الخطوات على السيرفر عبر SSH. جهّز هاتف الرقم الجديد قبل فصل الرقم القديم. تظل أرقام الأدمن المستلمين محفوظة في الموقع، ولا تحتاج إلى تعديل ملف `.env`.

## 1. أوقف إرسال الإشعارات مؤقتًا

```bash
cd /opt/projects/memo
docker compose stop notifications
```

يستمر المتجر في استقبال الطلبات. تظل الإشعارات الجديدة للأدمن المؤهلين في الطابور حتى تعيد تشغيل الخدمة.

## 2. افصل رقم واتساب القديم

ينفّذ الأمر التالي تسجيل الخروج من جلسة Evolution الحالية. نفّذه مرة واحدة عند تغيير الرقم.

```bash
docker compose exec web python manage.py shell -c "from apps.orders.whatsapp.services import EvolutionAPIClient; EvolutionAPIClient()._request('DELETE', 'instance/logout')"
```

## 3. اربط الرقم الجديد

```bash
docker compose exec web python manage.py admin_whatsapp --qr
```

افتح واتساب على هاتف **الرقم الجديد**، ثم اختر **الأجهزة المرتبطة ← ربط جهاز** وامسح رمز QR الظاهر على السيرفر. احتفظ بالرمز لنفسك.

إذا انتهت صلاحية الرمز، أعد تنفيذ أمر `--qr`. إذا ظهر `Connection open` قبل مسح الرمز، فالجلسة ما زالت متصلة. تأكد من فصل الحساب القديم قبل المتابعة.

## 4. تحقّق من الاتصال واختبر الإرسال

```bash
docker compose exec web python manage.py admin_whatsapp
```

تأكد من ظهور `Connection open` وراجع أسماء المستلمين وآخر أربعة أرقام لكل حساب. إذا ظهر `Active recipients 0`، افتح [فريق العمل](https://memo-eg.io/dashboard/team/?admins=1) بحساب المدير الرئيسي وتأكد من تسجيل الأرقام وتفعيل صلاحية إدارة الطلبات.

أرسل رسالة اختبار لكل أدمن مؤهل دون بيانات عملاء.

```bash
docker compose exec web python manage.py admin_whatsapp --test
```

تأكد على هواتف المستلمين من وصول الرسالة **من الرقم الجديد** قبل تشغيل إشعارات الطلبات.

## 5. أعد تشغيل الإشعارات

```bash
docker compose start notifications
docker compose ps notifications
```

تأكد من أن حالة الخدمة `Up`. سيبدأ العامل بإرسال الإشعارات المعلّقة والجديدة. لمراجعة آخر محاولات الإرسال استخدم الأمر التالي.

```bash
docker compose logs --tail=40 notifications
```
