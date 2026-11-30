# جلسة مجلس الذكاء الاصطناعي — مراجعة Build 8 قبل اعتماد النسخة

## القرار المطلوب
نريد مراجعة جماعية فعلية للنسخة الحالية من Control Keyboard على فرع `release/play-store-readiness`، الإصدار `1.5.2` ورقم البناء `8`. لا تنفذوا تغييرات في الكود. المطلوب تشخيص مستقل من ثلاثة أعضاء ثم توصية مشتركة قابلة للتنفيذ، لأن النسخة السابقة لا تُعد معتمدة من المجلس.

## حقائق يجب التحقق منها في الملفات الفعلية
- `SensitiveAppPolicy.kt`: قائمة حزم حساسة صريحة (PayPal وVenmo وRevolut وCoinbase وKraken وMetaMask وTrust Wallet وAuthy وDuo Mobile) مع مطابقة tokens مثل password وbitwarden وauthenticator وvault وwallet وbank.
- `ControlKeyboardService.kt`: `isSensitiveApp()` يستدعي السياسة؛ `isPersonalizedInputAllowed()` و`isClipboardChipAllowed()` يفحصان حقول كلمات المرور والبريد والروابط والعناوين، ورايات NO_SUGGESTIONS وIME_FLAG_NO_PERSONALIZED_LEARNING، والمتصفحات/التطبيقات الحساسة. يجب فحص مسار قراءة الحافظة الفعلي، توقيت القراءة، freshness، وClipDescription.EXTRA_IS_SENSITIVE، وعدم الخلط بين قراءة الحافظة وعرض المعاينة والإدراج بعد ضغط المستخدم.
- `SensitiveAppPolicyTest.kt`: توجد اختبارات وحدة لعدد محدود من أسماء الحزم، ويجب تقييم ما تغطيه وما لا تغطيه؛ لا تفترض أنها تختبر سلوك خدمة لوحة المفاتيح على جهاز حقيقي.
- `MainActivity.kt`: راجع نص سياسة الخصوصية الفعلي ومدى مطابقته لسلوك الحافظة والتطبيقات الحساسة. رابط السياسة العامة قد يكون فارغًا.
- `app/build.gradle.kts`: versionName 1.5.2 وversionCode 8.
- `.github/workflows/preview-apk.yml`: يبني اختبارات الوحدة ثم APK release موقّع ويتحقق من التوقيع.

## مهام الأعضاء الثلاثة
1. **المعماري الإبداعي وتجربة المستخدم:** قيّم تجربة المعاينة واللصق، وهل الحماية متوازنة أم تمنع استخدامًا طبيعيًا، وحدد الحالات التي تحتاج رسالة/سلوكًا أوضح.
2. **كبير المهندسين ومراجع الأمان:** راجع مسارات الكود والاختبارات والخصوصية تقنيًا. ابحث عن ثغرات منطقية أو false positives/false negatives في مطابقة أسماء الحزم، وحدد الاختبارات المطلوبة قبل النشر.
3. **استراتيجي المنتج وناقد السيناريوهات:** قيّم جاهزية الإصدار للاستخدام الحقيقي وGoogle Play، وحدد موانع الإطلاق مقابل التحسينات غير الحرجة، ووازن المخاطر مع أثرها على المستخدم.

## المطلوب في كل رأي
- اذكر الحقائق المؤكدة من الكود منفصلة عن الاستنتاجات والتوصيات.
- لا تكرر ملخص العضو السابق؛ أضف مراجعة مستقلة من زاويتك.
- حدد العيوب المحددة بأسماء الملفات/الدوال، لا توصيات عامة.
- أعطِ قرارًا صريحًا: صالح للاختبار فقط / صالح لإطلاق داخلي / غير جاهز للنشر، مع الأسباب.
- اقترح إصلاحات محددة بأولوية، ولا تنفذها الآن.
- حافظ على اللصق اليدوي الطبيعي؛ لا توصي بتعطيل اللصق بالكامل دون دليل قوي.
- لا تقترح INTERNET أو ML Kit أو صلاحيات جديدة أو جمع/تخزين الحافظة.
- لا تدّعِ اختبارًا على Galaxy A25 أو جهاز حقيقي ما لم يوجد دليل اختبار فعلي.

## شرط اكتمال المجلس
يجب أن ينجح الأعضاء الثلاثة بردود فعلية من ثلاثة موديلات مختلفة، مع تسجيل model ID الذي خدم كل دور. أي جلسة 2/3 أو رد مرفوض الجودة هي جلسة غير مكتملة ولا يجوز وصفها باتفاق المجلس. بعد اكتمال 3/3، اكتبوا خلاصة توافق/اختلاف وقرارًا موحدًا واضحًا.

## قاعدة التنفيذ
لا تغيّروا ملفات التطبيق أو تنشئوا APK في هذه الجلسة. المطلوب تقرير المجلس فقط. لا تعتمدوا Build 8 نهائيًا قبل مراجعة النتائج وتنفيذ ما يتفق عليه المجلس.

### 🎨 رؤية المعماري الإبداعي
لم يجتز أي موديل مجاني لهذا الدور فحص جودة الإجابة؛ لم نعتمد ردًا غير صالح.
**تفاصيل الفشل:** nvidia/nemotron-3.5-super-vl:free: HTTP 429: {"error":{"message":"Rate limit exceeded: free-models-per-day. Add 10 credits to unlock 1000 free model requests per day: https://openrouter.ai/settings/credits?utm_source=api&utm_campaign=free_daily_limit","code":429,"metadata":{"headers":{"X-RateLimit-Limit" | nvidia/nemotron-3.5-super-vl:free: HTTP 429: {"error":{"message":"Rate limit exceeded: free-models-per-day. Add 10 credits to unlock 1000 free model requests per day: https://openrouter.ai/settings/credits?utm_source=api&utm_campaign=free_daily_limit","code":429,"metadata":{"headers":{"X-RateLimit-Limit" | particle-ai/particle-1:free: HTTP 429: {"error":{"message":"Rate limit exceeded: free-models-per-day. Add 10 credits to unlock 1000 free model requests per day: https://openrouter.ai/settings/credits?utm_source=api&utm_campaign=free_daily_limit","code":429,"metadata":{"headers":{"X-RateLimit-Limit" | particle-ai/particle-1:free: HTTP 429: {"error":{"message":"Rate limit exceeded: free-models-per-day. Add 10 credits to unlock 1000 free model requests per day: https://openrouter.ai/settings/credits?utm_source=api&utm_campaign=free_daily_limit","code":429,"metadata":{"headers":{"X-RateLimit-Limit" | openrouter/free: HTTP 429: {"error":{"message":"Rate limit exceeded: free-models-per-day. Add 10 credits to unlock 1000 free model requests per day: https://openrouter.ai/settings/credits?utm_source=api&utm_campaign=free_daily_limit","code":429,"metadata":{"headers":{"X-RateLimit-Limit" | openrouter/free: HTTP 429: {"error":{"message":"Rate limit exceeded: free-models-per-day. Add 10 credits to unlock 1000 free model requests per day: https://openrouter.ai/settings/credits?utm_source=api&utm_campaign=free_daily_limit","code":429,"metadata":{"headers":{"X-RateLimit-Limit"

### ⚙️ الرؤية الهندسية
لم يجتز أي موديل مجاني لهذا الدور فحص جودة الإجابة؛ لم نعتمد ردًا غير صالح.
**تفاصيل الفشل:** recursive/flint-v1.0:free: HTTP 429: {"error":{"message":"Rate limit exceeded: free-models-per-day. Add 10 credits to unlock 1000 free model requests per day: https://openrouter.ai/settings/credits?utm_source=api&utm_campaign=free_daily_limit","code":429,"metadata":{"headers":{"X-RateLimit-Limit" | recursive/flint-v1.0:free: HTTP 429: {"error":{"message":"Rate limit exceeded: free-models-per-day. Add 10 credits to unlock 1000 free model requests per day: https://openrouter.ai/settings/credits?utm_source=api&utm_campaign=free_daily_limit","code":429,"metadata":{"headers":{"X-RateLimit-Limit" | particle-ai/particle-1:free: HTTP 429: {"error":{"message":"Rate limit exceeded: free-models-per-day. Add 10 credits to unlock 1000 free model requests per day: https://openrouter.ai/settings/credits?utm_source=api&utm_campaign=free_daily_limit","code":429,"metadata":{"headers":{"X-RateLimit-Limit" | particle-ai/particle-1:free: HTTP 429: {"error":{"message":"Rate limit exceeded: free-models-per-day. Add 10 credits to unlock 1000 free model requests per day: https://openrouter.ai/settings/credits?utm_source=api&utm_campaign=free_daily_limit","code":429,"metadata":{"headers":{"X-RateLimit-Limit" | openrouter/free: HTTP 429: {"error":{"message":"Rate limit exceeded: free-models-per-day. Add 10 credits to unlock 1000 free model requests per day: https://openrouter.ai/settings/credits?utm_source=api&utm_campaign=free_daily_limit","code":429,"metadata":{"headers":{"X-RateLimit-Limit" | openrouter/free: HTTP 429: {"error":{"message":"Rate limit exceeded: free-models-per-day. Add 10 credits to unlock 1000 free model requests per day: https://openrouter.ai/settings/credits?utm_source=api&utm_campaign=free_daily_limit","code":429,"metadata":{"headers":{"X-RateLimit-Limit"

### 🧠 رؤية استراتيجية المنتج
لم يجتز أي موديل مجاني لهذا الدور فحص جودة الإجابة؛ لم نعتمد ردًا غير صالح.
**تفاصيل الفشل:** nvidia/nemotron-3.5-super-vl:free: HTTP 429: {"error":{"message":"Rate limit exceeded: free-models-per-day. Add 10 credits to unlock 1000 free model requests per day: https://openrouter.ai/settings/credits?utm_source=api&utm_campaign=free_daily_limit","code":429,"metadata":{"headers":{"X-RateLimit-Limit" | nvidia/nemotron-3.5-super-vl:free: HTTP 429: {"error":{"message":"Rate limit exceeded: free-models-per-day. Add 10 credits to unlock 1000 free model requests per day: https://openrouter.ai/settings/credits?utm_source=api&utm_campaign=free_daily_limit","code":429,"metadata":{"headers":{"X-RateLimit-Limit" | recursive/flint-v1.0:free: HTTP 429: {"error":{"message":"Rate limit exceeded: free-models-per-day. Add 10 credits to unlock 1000 free model requests per day: https://openrouter.ai/settings/credits?utm_source=api&utm_campaign=free_daily_limit","code":429,"metadata":{"headers":{"X-RateLimit-Limit" | recursive/flint-v1.0:free: HTTP 429: {"error":{"message":"Rate limit exceeded: free-models-per-day. Add 10 credits to unlock 1000 free model requests per day: https://openrouter.ai/settings/credits?utm_source=api&utm_campaign=free_daily_limit","code":429,"metadata":{"headers":{"X-RateLimit-Limit" | openrouter/free: HTTP 429: {"error":{"message":"Rate limit exceeded: free-models-per-day. Add 10 credits to unlock 1000 free model requests per day: https://openrouter.ai/settings/credits?utm_source=api&utm_campaign=free_daily_limit","code":429,"metadata":{"headers":{"X-RateLimit-Limit" | openrouter/free: HTTP 429: {"error":{"message":"Rate limit exceeded: free-models-per-day. Add 10 credits to unlock 1000 free model requests per day: https://openrouter.ai/settings/credits?utm_source=api&utm_campaign=free_daily_limit","code":429,"metadata":{"headers":{"X-RateLimit-Limit"

<!-- COUNCIL_PARTIAL: 0/3 -->
