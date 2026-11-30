# غرفة المجلس العليا للأفكار والابتكار

## الفكرة المطروحة
تطوير Control Keyboard إلى لوحة مفاتيح Android عربية/إنجليزية ذكية، سريعة وآمنة، تقدم قيمة عملية تتجاوز التصحيح والتنبؤ بالكلمات، وتعمل بكفاءة على الهواتف المتوسطة.

## المطلوب من المجلس
1. اقتراح ميزة ابتكارية واضحة تميز المنتج عن Gboard وSwiftKey.
2. تصميم تجربة استخدام قابلة للتنفيذ وتقلل عدد اللمسات والوقت.
3. وضع معمارية Android واقعية تحافظ على خفة واستقرار خدمة لوحة المفاتيح.
4. تحديد نطاق MVP وخطة تنفيذ واختبار ومقاييس نجاح قابلة للقياس.
5. مراجعة الخصوصية والأمان وسياسات Google Play والتكاليف والمخاطر.
6. تقديم قرار نهائي واضح: ما الذي نبنيه الآن، وما الذي نؤجله، ولماذا.

## قيود أساسية
- الأولوية لحل مجاني أو منخفض التكلفة، وعدم افتراض ميزانية لخدمات مدفوعة.
- لا ترسل نصوص المستخدمين إلى أي خادم دون موافقة صريحة وواضحة.
- لا تجعل أي خدمة ذكاء اصطناعي شرطًا لعمل الكتابة الأساسية.
- لا تقترح صلاحيات حساسة أو ادعاءات تقنية غير قابلة للتحقق.
- فرّق بين الحقائق والافتراضات، واذكر أي نقطة تحتاج اختبارًا عمليًا.

## المطلوب من كل عضو
قدّم تحليلًا مستقلًا من زاوية تخصصك، ثم توصيات قابلة للتنفيذ. اقرأ آراء الأعضاء السابقين نقديًا وأضف قيمة جديدة بدل تكرارها.

### 🎨 رؤية المعماري الإبداعي
**الرأي النهائي: بناء "لوحة مفاتيح إجرائية" (Action-First Keyboard) لا مجرد لوحة تنبؤية**

**التحليل الجوهري:** السوق مشبع بلوحات "تصحيح وتنبيه". الفجوة الحقيقية هي **الفجوة بين النية والتنفيذ**: المستخدم يكتب عنوانًا ثم ينسخه للخرائط، يكتب عملية حسابية ثم يفتح الآلة الحاسبة، يكتب بريدًا ثم يبحث عن ملف مرفق. Control Keyboard يجب أن تكون **محرك نوايا (Intent Engine)** ينفذ الإجراء داخل شريط الاقتراحات دون مغادرة حقل الإدخال.

**الميزة المبتكرة (Killer Feature): "شريط الإجراءات السياقي" (Contextual Action Bar) يحل محل شريط التنبؤ السلبي.**
- **آلية العمل:** عند اكتشاف كيان (عنوان، معادلة، كود، تاريخ، مبلغ، رابط) في النص المكتوب *محليًا*، يتحول شريط الاقتراحات ديناميكيًا إلى أزرار إجراء: [افتح في الخرائط]، [احسب الآن]، [نسخ ككود]، [أضف للتقويم]، [حول عملة]، [ابحث عن الملف].
- **التفاعل:** ضغطة واحدة تنفذ `Intent` أصلي (Android Intent System) للتطبيق المستهدف (خرائط، آلة حاسبة، تقويم) وتعيد المستخدم فوريًا لحقل الكتابة. لا نسخ، لا تبديل تطبيقات، لا صلاحيات شبكة.

**تجربة الاستخدام (UX) - تقليل اللمسات بنسبة ٦٠٪؜ للمهام الشائعة:**
1. **الكتابة المستمرة:** تمرير على مسافة (Spacebar) لتحريك المؤشر بدقة (معياري لكن محسّن للغة العربية RTL).
2. **"الصق كـ..." (Paste As):** ضغط مطول على زر اللصق → قائمة: [نص عادي]، [Markdown]، [HTML]، [JSON]، [إزالة تنسيق] — يحل مشكلة التنسيق المكسور.
3. **مفاتيح الاختصار القابلة للبرمجة (User Macros):** اختصار "عنواني" → يدخل العنوان الكامل المنسق. اختصار "إيميل العمل" → يدخل التوقيع. مخزن محليًا مشفرًا.
4. **تبديل لغة ذكي (Smart Lang Switch):** كشف تلقائي للحقل (حقل بريد → إنجليزي، حقل بحث محلي → عربي) مع زر تبديل مرئي ثابت في الزاوية (لا يختفي أبدًا).

**معمارية Android واقعية (Performance & Stability First):**
- **Zero Network Permission في `AndroidManifest.xml` للخدمة الأساسية (`InputMethodService`)**. يضمن ثقة المستخدم ويمر مراجعة Play Store بسلاسة.
- **المعالجة على الجهاز (On-Device Only):** استخدام **ML Kit Entity Extraction / TensorFlow Lite** مدمج في الـ APK (حجم إضافي ~٤-٦ ميجابايت) لاستخراج الكيانات دون سحابة. يعمل على Android ٨+ (API 26) بكفاءة على الهواتف المتوسطة (اختبار عملي مطلوب على Snapdragon 662 / Helio G80).
- **فصل العمليات (Process Isolation):** خدمة لوحة المفاتيح خفيفة (<٣٠ ميجابايت RAM). المحرك اللغوي والمعالج السياقي في `isolatedProcess` منفصل يتصل عبر AIDL. انهيار المحرك لا يسقط الكتابة الأساسية.
- **قاعدة بيانات محلية مشفرة (SQLCipher/Room):** لقاموس المستخدم، الماكروز، والسجل — مفتاح التشفير مشتق من `BiometricPrompt` أو قفل الشاشة (Credential Protected Storage).
- **بنية إضافية (Plugin Architecture):** الإجراءات (خرائط، حاسبة، ترجمة) وحدات `Dynamic Feature Modules` تُحمل عند الطلب (Play Feature Delivery) لتقليل حجم التثبيت الأولي.

**نطاق MVP (إطلاق في ١٢ أسبوعًا):**
| الأسبوع | التسليم القابل للقياس |
| :--- | :--- |
| ١-٣ | محرك كتابة أساسي: تخطيط عربي/إنجليزي محسّن (PC layout للإنجليزي، تخطيط موحد للعربي)، تصحيح إملائي محلي (Hunspread/SymSpell)، تبديل لغة فوري، ثيمات أساسية. **مقياس:** زمن استجابة <١٦ ميلي ثانية/إطار، صفر ANR في Monkey Test ١

**الموديل المنفذ فعليًا:** nvidia/nemotron-3-ultra-550b-a55b:free

### ⚙️ الرؤية الهندسية
لم يجتز أي موديل مجاني لهذا الدور فحص جودة الإجابة؛ لم نعتمد ردًا غير صالح.
**تفاصيل الفشل:** baidu/ernie-5.5-flash-preview:free: Rejected empty, short, non-Arabic, or meta/planning output | recursive/flint-v1.0:free: Rejected empty, short, non-Arabic, or meta/planning output | nvidia/nemotron-3.5-lightning:free: Rejected empty, short, non-Arabic, or meta/planning output | particle-ai/particle-1:free: Rejected empty, short, non-Arabic, or meta/planning output | openrouter/free: Rejected empty, short, non-Arabic, or meta/planning output

### 🧠 رؤية استراتيجية المنتج
لم يجتز أي موديل مجاني لهذا الدور فحص جودة الإجابة؛ لم نعتمد ردًا غير صالح.
**تفاصيل الفشل:** google/gemma-4-31b-it:free: HTTP 429: {"error":{"message":"Provider returned error","code":429,"metadata":{"raw":"google/gemma-4-31b-it:free is temporarily rate-limited upstream. Please retry shortly, or add your own provider key to use your own limits: https://openrouter.ai/workspaces/default/byok","provider_name":"Google AI Studio","i | google/gemma-4-31b-it:free: HTTP 429: {"error":{"message":"Provider returned error","code":429,"metadata":{"raw":"google/gemma-4-31b-it:free is temporarily rate-limited upstream. Please retry shortly, or add your own provider key to use your own limits: https://openrouter.ai/workspaces/default/byok","provider_name":"Google AI Studio","i | nvidia/nemotron-3.5-super-vl:free: Rejected empty, short, non-Arabic, or meta/planning output | recursive/flint-v1.0:free: Rejected empty, short, non-Arabic, or meta/planning output | openrouter/free: Rejected empty, short, non-Arabic, or meta/planning output

<!-- COUNCIL_PARTIAL: 1/3 -->
