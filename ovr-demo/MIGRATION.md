# الترحيل والتشغيل والتراجع

## قبل نافذة الانتقال

1. اختبر نسخة منفصلة داخل بيئة التجمع. ثبّت Python 3.12، ثم نفّذ الأوامر من مجلد المصدر. تُستخدم حزمة sqlcipher3-binary لتوفير SQLite المشفّر. تبعيات الاختبار منفصلة عن صورة الخدمة.
2. حدّد ملف قاعدة التشغيل الفعلي من OVR_DB وسجّل عدد البلاغات والحسابات وآخر مرجع. احفظ صورة الإصدار السابق وإعداداته. أوقف خدمة التطبيق وعامل البريد القديمين خلال التحويل النهائي. استخدم لقطة متسقة تشمل WAL أو SQLite backup API. تحقّق من فتح اللقطة واستعادة أعداد السجلات قبل المتابعة.
3. أنشئ مفتاحين عشوائيين مستقلين في مخزن أسرار التجمع، كل منهما 32 بايت ممثلة بـ64 خانة hex. احقنهما في البيئة باسم OVR_DB_KEY وOVR_BACKUP_KEY. سجّل إصدار كل مفتاح مع اسم النسخة وتاريخها. احفظ الإصدار القديم طوال مدة الاحتفاظ بنسخه.
4. عيّن OVR_DB لمسار الملف المشفّر الجديد، وOVR_ADMIN_USERNAME لاسم الدخول التقني. الاسم الافتراضي المتوافق هو ovr-admin. عند أول تشغيل لحساب تقني جديد، احقن OVR_ADMIN_HASH الصادر من أداة التهيئة أدناه. استورد ناتجها مباشرة إلى مخزن أسرار الجهة. تستخدم الحسابات القديمة تجزئة كلمة مرورها المخزنة. تُلغى الجلسات القديمة عند ترحيل مهلة الخمول ويُعاد تسجيل الدخول.
5. جهّز عنوان HTTPS الرسمي وSMTP وDNS داخل المملكة. عيّن OVR_SMTP_HOST وOVR_MAIL_FROM وOVR_PORTAL_URL. المنفذ الافتراضي 587 مع STARTTLS، و465 يستخدم TLS من بداية الاتصال. عيّن OVR_SMTP_USER وOVR_SMTP_PASSWORD إذا تطلب المرحّل ذلك. يخص إعداد البريد إشعارات البلاغات فقط. عند الترقية تُحذف جداول رموز البريد والمصادقة من قاعدة التشغيل. تبقى الطلبات المعلقة بانتظار اعتمادها وتُستخدم كلمات المرور الحالية.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
export OVR_ADMIN_HASH="$(python bootstrap_password.py)"
```

## تحويل قاعدة موجودة

يفترض المثال أن اللقطة القديمة المتسقة موجودة في /secure/legacy.sqlite3، وأن المجلدين /secure و/data مقيّدا الوصول. كل أمر ينشئ ملف وجهة جديدًا ويرفض الكتابة على ملف موجود.

```sh
python storage.py migrate /secure/legacy.sqlite3 /data/ovr.sqlite3
export OVR_DB=/data/ovr.sqlite3
python -c "import app; app.init()"
python migrate_tracking.py
python ledger.py verify
```

تنسخ عملية التحويل الجداول إلى SQLCipher وتفحص سلامة الوجهة. تهيئة التطبيق تعيد تسمية جدول الحسابات السابق، وتضيف الحقول والفهارس بصورة قابلة للتكرار، وتحافظ على مفاتيح البلاغات وأرقامها. خطوة migrate_tracking اختيارية وتقوي تجزئات المفاتيح القديمة دون تغيير القيمة التي كتبها المبلّغ. لا تشغّل clear_trial.py على بيانات المستشفى. هي أداة منفصلة تتطلب --confirm-wipe وتتلف بيانات البلاغات والحسابات غير الإدارية.

## تشغيل الخدمة

- شغّل الحاوية تحت UID/GID 10001 مع وحدة تخزين قابلة للكتابة على /data. امنع بقية المستخدمين من قراءة المجلد. قيد منفذ التطبيق خلف الوكيل واضبط OVR_PUBLIC=1. يحتاج الوكيل إلى استبدال X-Forwarded-For بقيمة موثوقة قبل تفعيل OVR_TRUSTED_PROXY=1. اتركه معطّلًا عند الاتصال المباشر.
- يمكن لفريق التسليم بناء صورة الاختبار بالأمر التالي. يقرأ Dockerfile صورة أساس مثبتة ببصمة. افحص صورة الحاوية الناتجة في سجل التجمع قبل الإطلاق. يتحقق HEALTHCHECK من /healthz.
- للتشغيل داخل بيئة معزولة بدون الحاوية، فك الشعار ثم شغّل التطبيق. يستمع افتراضيًا على loopback والمنفذ 8765. استخدم OVR_HOST أو OVR_PORT لتغييرهما.

```sh
docker build -t ovr:security-review .
python -c "import pathlib,base64; pathlib.Path('logo.png').write_bytes(base64.b64decode(pathlib.Path('logo.b64').read_bytes()))"
python app.py
```

| المتغير | الاستخدام |
|---|---|
| OVR_IDLE_MINUTES | مهلة الخمول بالدقائق، افتراضيًا 30 |
| OVR_MAX_CONNECTIONS | سقف الاتصالات المتزامنة، افتراضيًا 48 |
| OVR_LIMIT_LOGIN / OVR_LIMIT_REGISTER / OVR_LIMIT_CREATE | حصص كل عنوان خلال خمس دقائق، القيم الافتراضية 60 / 12 / 20 |
| OVR_POW_DIFFICULTY | صفر لإيقاف إثبات العمل، أو 1–5 لعدد خانات الصفر الست عشرية، يبدأ الضبط التجريبي بقيمة منخفضة |
| OVR_POW_SECRET | سر مستقل لا يقل عن 32 حرفًا عند تفعيل إثبات العمل؛ يعمل Web Crypto عبر HTTPS أو loopback |
| OVR_AUDIT_READERS | قائمة معرّفات حسابات داخلية ثابتة مفصولة بفواصل، لحسابات الأمن المصرح لها. استخرج معرّف الحساب المعيّن داخل بيئة الإدارة المقيدة |
| OVR_AUDIT_RETENTION_DAYS | نافذة التدقيق الحي، افتراضيًا 365 يومًا. تُحدّد الجهة القيمة ودورية الأرشفة وإتلاف الأرشيف |
| OVR_FEEDBACK_EVENT | معرّف حدث الإنجاز في الخط الزمني؛ الافتراضي feedback_sent |

## النسخ الاحتياطي وتدوير المفاتيح

```sh
python storage.py backup /data/ovr.sqlite3 /secure/ovr-backup-001.sqlite3
python storage.py restore /secure/ovr-backup-001.sqlite3 /secure/restored-001.sqlite3
```

ينسخ backup لقطة متسقة ويشفّرها بمفتاح النسخ. اختبر الاستعادة في مجلد منعزل، واضبط OVR_DB لمسار الملف المستعاد وOVR_DB_KEY للإصدار المستهدف. راجع تعداد البلاغات والقولبة والأدوار ومفتاح تتبع سابق في بيئة قبول تستخدم بيانات اختبار مصرحًا بها. لا ترسل البريد من النسخة المستعادة أثناء الاختبار.

للتدوير أوقف الخدمة، واحقن المفتاح السابق باسم OVR_OLD_DB_KEY والجديد باسم OVR_DB_KEY، ثم نفّذ الأمر التالي. تحقق من الملف الناتج ثم وجّه الخدمة إليه واحتفظ بالملف القديم محميًا وفق سياسة الجهة.

```sh
python storage.py rotate /data/ovr.sqlite3 /data/ovr-v2.sqlite3
```

## سجل التدقيق والتعافي

صدّر رأس السلسلة دوريًا إلى وجهة مستقلة محدودة الكتابة. تطبع أداة التحقق تجزئة آخر سجل بعد فحص الترابط. يحصل قارئ الأمن عبر جلسة معتمدة على دفعات من /api/security/audit?after=0، ويستخدم آخر id للدفعة التالية. يحتفظ export بمعرّفات التشغيل ولذلك يُحفظ الناتج في موقع محمي. تُستدعى archive بجدول زمني لإخراج الجزء المنتهي في قاعدة مشفّرة بمفتاح النسخ ثم تحريك نقطة البداية. استخدم اسم وجهة فريدًا لكل عملية.

```sh
python ledger.py verify
python ledger.py archive --destination /secure/audit-segment-001.sqlite3
```

## قبول النسخة والتراجع

1. افحص /healthz ثم دخول الأدمن وتغيير الكلمة الأولية. تحقق من نجاح قراءة البلاغ ورفض تعديل مساره بواسطة حساب مدير الجودة ونجاح إدارة حساب مصرح.
2. سجّل حسابًا للنطاق المؤسسي، اختبر ظهور الطلب فور التسجيل ورفض دخوله قبل الاعتماد، ثم اعتمده حسب القسم والدور واختبر الدخول بكلمة المرور ومهلة الخمول.
3. اختبر بلاغًا عاديًا ومجهولًا، وفتح مفتاح تتبع قديم، ومراجعة الضرر، وملاحظات الإغلاق، وقياس التغذية الراجعة، وتصدير Excel وسجل التدقيق. اختبر وردية فعلية ومستخدمين من خلف عنوان NAT واحد.
4. نفّذ استعادة تجريبية موثّقة، وافحص صورة الحاوية وTLS والسجلات وحفظ مفاتيح النسخ. احصل على موافقة الجودة والأمن والتشغيل قبل بدء استقبال البيانات.
5. إذا فشل التحقق قبل فتح الكتابة، أوقف النسخة الجديدة وأعد توجيه الخدمة السابقة إلى اللقطة القديمة المتسقة. إذا دخلت بلاغات بعد التحويل، جمّد الكتابة واحتفظ بالقاعدتين ومفاتيحهما. لا تستبدل قاعدة التشغيل بلقطة أقدم قبل حصر البلاغات الجديدة والموافقة على خطة المصالحة. يستطيع الإصدار السابق فتح قاعدة SQLite القديمة فقط. لا يعالج الرجوع لصورة تطبيق أقدم تغيّر التشفير أو المخطط تلقائيًا.

## إشعارات مسار البلاغ

عيّن OVR_RISK_LEAD_USERNAMES لأسماء دخول رؤساء إدارة المخاطر المفوضين، مفصولة بفواصل. عند وجود حساب مخاطر نشط واحد يستخدمه النظام تلقائياً. إذا تعددت الحسابات ولم يُحدّد الرئيس فلا تُرسل حصة الرئيس في إشعارات التدقيق وطلب الإغلاق والإغلاق النهائي. يصل إشعار الاستلام الأول إلى حسابات إدارة المخاطر النشطة. اضبط SMTP وعنوان المنصة الرسمي وأرسل بلاغ قبول تشغيلي للتحقق من التسليم لصناديق المستشفى. تتضمن الرسائل رقم البلاغ وحالته ومرحلته والقسم المُبلّغ ووقت الانتقال بتوقيت الرياض. يستخدم المُبلّغ مجهول الهوية قناة التتبع الخاصة به.

يمكن ضبط OVR_QUALITY_CONTACT_EMAIL بالبريد المؤسسي المعتمد لقسم الجودة لعرضه في صفحة «حول الموقع» العامة.

## Account and incident review update

The service adds the staff badge number and the rejected-registration archive on startup. Existing disabled accounts are not classified retrospectively as rejected. New rejections retain the application details and the recorded reason. Populate the employee number on existing department-head accounts before their next signature. A typed signature records the signed-in person's name, badge and Riyadh date at submission. Returning a report keeps its reference and tracking key. Reports previously marked rejected are restored to returned on startup, with their reason and tracking key intact. Only registration requests have a rejection archive. Guest tracking exposes the return reason and accepts a corrected narrative without disclosing the original clinical record.

## System-calculated section 11

Submission and resubmission to the current risk inbox occur in the same transaction. The 24-hour delivery answer uses the server-stamped inbox arrival and submission times. Current-workflow records predating the arrival timestamp use the submission transaction timestamp. The operational receipt SLA still measures when Risk Management acknowledges the report. The 10-day response answer uses review and department response timestamps for applicable risk levels. A new prevention response is made available in the portal in the same transaction that records feedback delivery. Existing feedback timestamps are retained. Manual inputs cannot override these answers. Risk-register inclusion remains a recorded decision by Risk Management. Previously recorded harm and review notes are retained for historical reports.
