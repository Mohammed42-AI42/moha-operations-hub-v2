# نشر MOHA على Render

1. ارفع محتويات هذا المجلد إلى جذر مستودع GitHub. يجب أن يكون `render.yaml` في جذر المستودع.
2. في Render اختر New > Blueprint ثم اربط المستودع ووافق على إنشاء Web Service وPostgreSQL.
3. عند إعداد متغيرات البيئة أدخل `MOHA_BOOTSTRAP_ADMIN_EMAIL` و`MOHA_BOOTSTRAP_ADMIN_NAME` و`MOHA_BOOTSTRAP_ADMIN_PASSWORD` (كلمة مرور قوية بطول 12 حرفًا على الأقل). لا تضعها في GitHub.
4. ابدأ النشر. عند أول تشغيل ينشئ التطبيق الجداول والمسؤول الأول تلقائيًا لأن `MOHA_AUTO_INIT_DB=1`.
5. بعد نجاح تسجيل الدخول، احذف متغير `MOHA_BOOTSTRAP_ADMIN_PASSWORD` من Environment في Render، ثم نفّذ Manual Deploy. اترك `MOHA_AUTO_INIT_DB=1` أو أوقفه بعد التأكد من تهيئة قاعدة البيانات.
6. افتح رابط الخدمة ثم `/login`.

تنبيه: التهيئة التلقائية تنشئ الجداول في قاعدة PostgreSQL جديدة فقط؛ لا تنفذ ترحيلات مخطط قاعدة بيانات قديمة. لا تستخدم قاعدة SQLite المحلية في Render. احتفظ بنسخة احتياطية من أي بيانات مهمة.
