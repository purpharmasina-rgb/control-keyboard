import os
import re
import sys
import time
from pathlib import Path

import requests

COUNCIL_FILE = Path("council.md")
DONE_MARKER = "<!-- COUNCIL_DONE -->"
PARTIAL_PREFIX = "<!-- COUNCIL_PARTIAL:"
TIMEOUT = (10, 150)
SESSION = requests.Session()

# Three independently prompted models; two providers currently have confirmed free access.
ROLES = [
    {
        "role": "المعماري الإبداعي وتجربة المستخدم",
        "instruction": "راجع واجهات التطبيق الرئيسية والكيبورد بصريًا ووظيفيًا. ركّز على سهولة الاستخدام العربي/الإنجليزي، ترتيب العناصر، كثافة الأزرار، التباعد، وإمكانية الاستخدام بيد واحدة.",
        "heading": "🎨 رؤية المعماري الإبداعي",
        "provider": "Google Gemini API Free",
        "model": "gemini-3.6-flash",
        "key_env": "GEMINI_API_KEY",
        "endpoint": "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.6-flash:generateContent",
        "kind": "gemini",
    },
    {
        "role": "كبير المهندسين ومراجع المعمارية",
        "instruction": "راجع الواجهات من منظور هندسي وعملي. حدّد التناقض بين التسميات والسلوك، ومشكلات تخطيط Android، حالات portrait/landscape والشاشات الصغيرة، وأي تغييرات واجهة قد تكسر وظائف الكيبورد.",
        "heading": "⚙️ الرؤية الهندسية",
        "provider": "Cloudflare Workers AI Free",
        "model": "@cf/zai-org/glm-4.7-flash",
        "key_env": "CLOUDFLARE_API_TOKEN",
        "account_env": "CLOUDFLARE_ACCOUNT_ID",
        "endpoint": "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/@cf/zai-org/glm-4.7-flash",
        "kind": "cloudflare",
    },
    {
        "role": "استراتيجي المنتج وناقد السيناريوهات",
        "instruction": "قيّم جودة المنتج وتجربة المستخدم اليومية. رتّب العيوب حسب أثرها، وافصل الضروري عن التحسين التجميلي، واقترح تصورًا متماسكًا لا يربك المستخدم.",
        "heading": "🧠 رؤية استراتيجية المنتج",
        "provider": "Cloudflare Workers AI Free",
        "model": "@cf/openai/gpt-oss-120b",
        "key_env": "CLOUDFLARE_API_TOKEN",
        "account_env": "CLOUDFLARE_ACCOUNT_ID",
        "endpoint": "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/@cf/openai/gpt-oss-120b",
        "kind": "cloudflare",
    },
]

META_MARKERS = (
    "we need to produce", "need to produce", "let's craft", "lets craft",
    "let's draft", "lets draft", "now check", "word count", "need mention",
    "must act as", "we need answer", "we need to write", "we need to respond",
    "i should answer", "i need to", "we should", "let me", "chain of thought",
    "internal reasoning", "final only", "the user asked", "the user wants",
    "proceed:", "let's write", "lets write", "here is the plan",
    "here's the plan", "write in arabic", "check word count",
    "سأقوم بكتابة", "سأكتب الإجابة", "يجب أن أقدم", "دعني أصوغ",
    "أحتاج إلى كتابة", "الآن سأكتب", "سأقوم بصياغة",
)


def fail(message):
    print(f"Error: {message}", file=sys.stderr)
    raise SystemExit(1)


def extract_text(result, kind):
    if kind == "cloudflare":
        cloud_result = result.get("result") or {}
        response_text = cloud_result.get("response") or ""
        if response_text:
            return response_text
        choices = cloud_result.get("choices") or result.get("choices") or []
        if choices:
            content = (choices[0].get("message") or {}).get("content")
            if isinstance(content, list):
                return "\n".join(
                    p.get("text", "") for p in content if isinstance(p, dict)
                )
            return content if isinstance(content, str) else ""
        return ""
    if kind == "gemini":
        candidates = result.get("candidates") or []
        if not candidates:
            return ""
        parts = ((candidates[0].get("content") or {}).get("parts") or [])
        return "\n".join(p.get("text", "") for p in parts if isinstance(p, dict))
    choices = result.get("choices") or []
    if not choices:
        return ""
    content = (choices[0].get("message") or {}).get("content")
    if isinstance(content, list):
        content = "\n".join(
            p.get("text", "") for p in content if isinstance(p, dict)
        )
    return content if isinstance(content, str) else ""


def validate_answer(answer):
    answer = answer.strip()
    if not answer:
        return ""
    lowered = answer.lower()
    if any(marker in lowered for marker in META_MARKERS):
        return ""
    # Validate substantive Arabic content by character volume, not a brittle
    # whitespace word-count threshold (Arabic compounds and model formatting vary).
    arabic_chars = len(re.findall(r"[\u0600-\u06FF]", answer))
    if arabic_chars < 35 or len(answer) < 120:
        return ""
    return answer


def request_model(config, prompt):
    api_key = os.environ[config["key_env"]].strip()
    if config["kind"] == "cloudflare":
        account_id = os.environ[config["account_env"]].strip()
        endpoint = config["endpoint"].format(account_id=account_id)
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "أنت عضو متخصص في مجلس مراجعة منتج برمجي. اكتب رأيك النهائي بالعربية. "
                        "لا تعرض التفكير الداخلي أو ملاحظات تحضيرية. ابدأ مباشرة بالتحليل."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "max_tokens": 2400,
            "temperature": 0.3,
        }
    elif config["kind"] == "gemini":
        endpoint = config["endpoint"]
        headers = {
            "x-goog-api-key": api_key,
            "Content-Type": "application/json",
        }
        payload = {
            "systemInstruction": {
                "parts": [{
                    "text": (
                        "أنت عضو متخصص في مجلس مراجعة منتج برمجي. اكتب رأيك النهائي بالعربية. "
                        "لا تعرض التفكير الداخلي أو ملاحظات تحضيرية. ابدأ مباشرة بالتحليل."
                    )
                }]
            },
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.3, "maxOutputTokens": 2400},
        }
    else:
        endpoint = config["endpoint"]
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": config["model"],
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "أنت عضو متخصص في مجلس مراجعة منتج برمجي. اكتب رأيك النهائي بالعربية. "
                        "لا تعرض التفكير الداخلي أو ملاحظات تحضيرية. ابدأ مباشرة بالتحليل."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "max_tokens": 2400,
            "temperature": 0.3,
        }

    last_error = ""
    for attempt in range(3):
        try:
            response = SESSION.post(
                endpoint, headers=headers, json=payload, timeout=TIMEOUT
            )
            if response.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                last_error = f"HTTP {response.status_code} temporary provider capacity/rate limit"
                retry_after = response.headers.get("Retry-After")
                delay = float(retry_after) if retry_after and retry_after.replace(".", "", 1).isdigit() else 8 * (attempt + 1)
                time.sleep(min(delay, 45))
                continue
            if not response.ok:
                return "", f"HTTP {response.status_code}: {response.text[:240]}"
            try:
                data = response.json()
            except ValueError:
                return "", "Invalid JSON response"
            answer = validate_answer(extract_text(data, config["kind"]))
            if not answer:
                raw = extract_text(data, config["kind"])
                arabic_count = len(re.findall(r"[\u0600-\u06FF]", raw))
                word_count = len(raw.split())
                last_error = (
                    f"Arabic quality retry: chars={len(raw)}, "
                    f"Arabic={arabic_count}, words={word_count}"
                )
                if attempt < 2:
                    prompt += (
                        "\n\nأعد صياغة الإجابة الآن بالعربية فقط، "
                        "في 100-150 كلمة مفيدة ومباشرة. ابدأ بالنتيجة، "
                        "ولا تكتب أي تمهيد أو تفكير داخلي."
                    )
                    time.sleep(2)
                    continue
                return "", last_error
            return answer, ""
        except requests.Timeout:
            last_error = "Request timeout"
        except requests.RequestException as exc:
            last_error = f"{type(exc).__name__}: {str(exc)[:160]}"
        if attempt < 2:
            time.sleep(3 * (attempt + 1))
    return "", last_error or "Provider request failed"


if not COUNCIL_FILE.is_file():
    fail("council.md was not found.")

missing = []
for role in ROLES:
    for env_name in (role["key_env"], role.get("account_env")):
        if env_name and not os.environ.get(env_name, "").strip():
            missing.append(env_name)
if missing:
    fail("Missing GitHub Actions secrets: " + ", ".join(missing))

current = COUNCIL_FILE.read_text(encoding="utf-8")
base = current.split("### 🎨 رؤية المعماري الإبداعي", 1)[0]
base = base.split(PARTIAL_PREFIX, 1)[0].rstrip()
if not base:
    fail("The council proposal is empty.")

transcript = base
successes = []
failures = []

for config in ROLES:
    prompt = f"""دورك: {config['role']}
مهمتك: {config['instruction']}

قدّم رأيًا مستقلًا بالعربية الواضحة في 100 إلى 150 كلمة.
افصل الحقائق المؤكدة عن الاستنتاجات. اذكر مواضع محددة أو عناصر واجهة واضحة،
وصنّف الملاحظات إلى: خطأ وظيفي / تسمية أو معلومة مضللة / UX وتصميم / تجميل.
حدّد الأولوية P0/P1/P2، واقترح حلولًا عملية. لا تفترض أنك اختبرت التطبيق على هاتف حقيقي.
لا تكرر رأي الأعضاء السابقين.

سياق الجلسة:
{transcript[-9000:]}
"""
    answer, error = request_model(config, prompt)
    if answer:
        transcript += (
            f"\n\n### {config['heading']}\n{answer}"
            f"\n\n**المزود والموديل المنفذان فعليًا:** "
            f"{config['provider']} / {config['model']}"
        )
        successes.append(config["role"])
        print(f"PASS | {config['role']} | {config['provider']} | {config['model']}", flush=True)
    else:
        transcript += (
            f"\n\n### {config['heading']}\n"
            "لم يجتز رد هذا العضو فحص الجودة؛ لم نعتمد ردًا غير صالح.\n"
            f"**المزود/الموديل:** {config['provider']} / {config['model']}\n"
            f"**تفاصيل الفشل:** {error}"
        )
        failures.append(config["role"])
        print(f"FAIL | {config['role']} | {error}", flush=True)


# جولة النقاش المتبادل: كل عضو يراجع ردود العضوين الآخرين.
debate_failures = []
if len(successes) == len(ROLES):
    round_specs = [
        (
            "الجولة الثانية — مناقشة واعتراض",
            "اقرأ مراجعات الأعضاء الثلاثة. ناقش نقطتين تتفق معهما ونقطة تختلف معها، "
            "واختبر المقترحات من ناحية الأثر والمخاطر. لا تكرر تقريرك الأول. "
            "إذا اعترضت فاذكر السبب والدليل المتاح، ولا تخترع حقائق."
        ),
        (
            "الجولة الثالثة — الحكم النهائي",
            "بعد الاطلاع على المراجعات والمناقشة السابقة، أصدر حكمك النهائي: "
            "ما التوصيات التي تتمسك بها؟ ما الذي غيّرت رأيك فيه؟ وما أفضل 10 تحسينات "
            "مرتبة بالأولوية؟ اكتب كل تحسين في سطر واحد مختصر يذكر العنصر والأولوية والإجراء. لا تترك القائمة فارغة. ميّز بين المؤكد وما يحتاج فحص الكود، ولا تكرر المقدمة."
        ),
    ]
    for round_name, instruction in round_specs:
        round_answers = []
        for config in ROLES:
            prompt = f"""أنت: {config['role']}
هذه {round_name}.
{instruction}

النقاش السابق:
{transcript[-18000:]}

اكتب بالعربية إجابة مباشرة لا تقل عن 70 كلمة. لا تعرض تفكيرًا داخليًا أو ملاحظات تحضيرية.
لا تدّعِ اختبار التطبيق على جهاز حقيقي. اربط كل حكم بما ورد في سياق المراجعة.
"""
            answer, error = request_model(config, prompt)
            if answer:
                transcript += (
                    f"\n\n### {round_name} — {config['heading']}\n{answer}"
                    f"\n\n**المزود والموديل:** {config['provider']} / {config['model']}"
                )
                round_answers.append(config["role"])
                print(f"PASS | {round_name} | {config['role']}", flush=True)
            else:
                debate_failures.append(f"{round_name}: {config['role']}: {error}")
                transcript += (
                    f"\n\n### {round_name} — {config['heading']}\n"
                    f"تعذر الحصول على رد صالح في هذه الجولة: {error}"
                )
                print(f"FAIL | {round_name} | {config['role']} | {error}", flush=True)
        print(f"ROUND_RESULT | {round_name} | {len(round_answers)}/3", flush=True)

if len(successes) == len(ROLES) and not debate_failures:
    transcript += f"\n\n## خلاصة المجلس\n"
    transcript += (
        "اكتملت ثلاث جولات: مراجعات مستقلة، نقاش واعتراض متبادل، ثم أحكام نهائية من الموديلات الثلاثة. "
        "المجلس يضم ثلاثة موديلات عبر مزودين اثنين (Google وCloudflare)، وليس ثلاثة مزودين مستقلين. "
        "لا يُعد أي اقتراح قرارًا تنفيذيًا إلا بعد مراجعة المستخدم."
    )
    transcript += f"\n\n{DONE_MARKER}"
    print("COUNCIL_COMPLETE: 3/3 distinct providers/models passed quality checks.", flush=True)
else:
    transcript += f"\n\n{PARTIAL_PREFIX} initial={len(successes)}/3; debate_failures={len(debate_failures)} -->"
    print(
        f"COUNCIL_INCOMPLETE: {len(successes)}/3; failed roles: "
        + ", ".join(failures),
        flush=True,
    )

COUNCIL_FILE.write_text(transcript + "\n", encoding="utf-8")
if failures or debate_failures:
    raise SystemExit(1)
