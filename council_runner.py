import os
import sys
import time
from pathlib import Path

import requests

COUNCIL_FILE = Path("council.md")
TIMEOUT = (10, 150)
SESSION = requests.Session()

ROLES = [
    {
        "role": "كاتب كوميديا وحوار مصري",
        "heading": "🎭 مراجعة كاتب الكوميديا",
        "provider": "Google Gemini API Free",
        "model": "gemini-3.6-flash",
        "key_env": "GEMINI_API_KEY",
        "endpoint": "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.6-flash:generateContent",
        "kind": "gemini",
        "focus": "طبيعية العامية المصرية، خفة الإفيه، المفارقة، بناء الضحكة، وتجنب النكت المصطنعة أو تكرار نفس الإفيه."
    },
    {
        "role": "محرر علمي ومستشار فلكي",
        "heading": "🔬 مراجعة الدقة العلمية",
        "provider": "Cloudflare Workers AI Free",
        "model": "@cf/zai-org/glm-4.7-flash",
        "key_env": "CLOUDFLARE_API_TOKEN",
        "account_env": "CLOUDFLARE_ACCOUNT_ID",
        "endpoint": "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/@cf/zai-org/glm-4.7-flash",
        "kind": "cloudflare",
        "focus": "صحة حقائق الزهرة، تبسيط العلم من غير محاضرة، وتصحيح أي معلومة أو صياغة مضللة مع الحفاظ على الكوميديا."
    },
    {
        "role": "مخرج شورتات وناقد شخصيات",
        "heading": "🎬 مراجعة الإخراج والإيقاع",
        "provider": "Cloudflare Workers AI Free",
        "model": "@cf/openai/gpt-oss-120b",
        "key_env": "CLOUDFLARE_API_TOKEN",
        "account_env": "CLOUDFLARE_ACCOUNT_ID",
        "endpoint": "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/@cf/openai/gpt-oss-120b",
        "kind": "cloudflare",
        "focus": "إيقاع الشورت، وضوح الحركة البصرية، توقيت الصمت والردود، واستمرارية شخصية ديلولو وكاجو."
    },
]

SYSTEM = (
    "أنت كاتب ومراجع محترف لعمل كوميدي علمي قصير باللهجة المصرية. "
    "اكتب بالعربية المصرية الطبيعية، بإفيهات مقتصدة ومواقف بصرية قابلة للتنفيذ. "
    "لا تعرض تفكيرًا داخليًا أو ملاحظات تحضيرية. لا تخترع حقائق علمية."
)

def extract_text(data, kind):
    if kind == "gemini":
        candidates = data.get("candidates") or []
        if not candidates:
            return ""
        parts = ((candidates[0].get("content") or {}).get("parts") or [])
        return "\n".join(p.get("text", "") for p in parts if isinstance(p, dict))
    result = data.get("result") or {}
    response = result.get("response")
    if isinstance(response, str) and response.strip():
        return response
    choices = result.get("choices") or data.get("choices") or []
    if not choices:
        return ""
    content = (choices[0].get("message") or {}).get("content")
    if isinstance(content, list):
        return "\n".join(p.get("text", "") for p in content if isinstance(p, dict))
    return content if isinstance(content, str) else ""

def request_model(config, prompt):
    key = os.environ.get(config["key_env"], "").strip()
    if not key:
        return "", "Missing secret " + config["key_env"]

    if config["kind"] == "gemini":
        endpoint = config["endpoint"]
        headers = {"x-goog-api-key": key, "Content-Type": "application/json"}
        payload = {
            "systemInstruction": {"parts": [{"text": SYSTEM}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.75, "maxOutputTokens": 3400},
        }
    else:
        account = os.environ.get(config.get("account_env", ""), "").strip()
        if not account:
            return "", "Missing secret " + config.get("account_env", "CLOUDFLARE_ACCOUNT_ID")
        endpoint = config["endpoint"].format(account_id=account)
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        payload = {
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": prompt},
            ],
            "max_tokens": 3400,
            "temperature": 0.75,
        }

    last_error = "No valid response"
    for attempt in range(3):
        try:
            response = SESSION.post(endpoint, headers=headers, json=payload, timeout=TIMEOUT)
            if response.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                retry = response.headers.get("Retry-After", "")
                delay = float(retry) if retry.replace(".", "", 1).isdigit() else 8 * (attempt + 1)
                time.sleep(min(delay, 45))
                continue
            if not response.ok:
                return "", f"HTTP {response.status_code}: {response.text[:220]}"
            answer = extract_text(response.json(), config["kind"]).strip()
            arabic_chars = sum("\u0600" <= c <= "\u06ff" for c in answer)
            if len(answer) >= 160 and arabic_chars >= 60:
                return answer, ""
            last_error = f"Response too short or not Arabic enough (chars={len(answer)}, Arabic={arabic_chars})"
        except requests.Timeout:
            last_error = "Request timeout"
        except (requests.RequestException, ValueError) as exc:
            last_error = f"{type(exc).__name__}: {str(exc)[:160]}"
        if attempt < 2:
            time.sleep(3 * (attempt + 1))
    return "", last_error

if not COUNCIL_FILE.is_file():
    raise SystemExit("council.md not found")

missing = sorted({
    name
    for role in ROLES
    for name in (role["key_env"], role.get("account_env"))
    if name and not os.environ.get(name, "").strip()
})
if missing:
    raise SystemExit("Missing GitHub Actions secrets: " + ", ".join(missing))

proposal = COUNCIL_FILE.read_text(encoding="utf-8").split("## نتائج المجلس", 1)[0].strip()
transcript = proposal + "\n\n## نتائج المجلس\n"
failures = []

rounds = [
    (
        "الجولة الأولى — مراجعة مستقلة",
        "راجع المسودة باستقلالية من زاوية تخصصك: " + "{focus}" + """
اكتب 180 إلى 250 كلمة. حدد أقوى 3 لحظات كوميدية، أضعف 3 مواضع، وأي خطأ علمي أو خلل في منطق الشخصية. اقترح تعديلات حوارية محددة باللهجة المصرية. لا تعِد كتابة الحلقة كلها في هذه الجولة.
"""
    ),
    (
        "الجولة الثانية — نقاش واعتراض",
        """اقرأ المسودة وآراء العضوين الآخرين في السياق. اذكر نقطتين تتفق معهما ونقطة تختلف معها، ثم اقترح صياغة موحدة لأهم مواضع الخلاف. لا تكرر تقريرك الأول، ولا توافق لمجرد المجاملة. ركز على ما يجعل الحلقة أضحك وأوضح وأدق.
"""
    ),
    (
        "الجولة الثالثة — النسخة النهائية المقترحة",
        """اكتب نسخة كاملة نهائية مقترحة للحلقة باللهجة المصرية، من 2:35 إلى 2:50 تقريبًا، مقسمة إلى 8 مشاهد مع توقيت تقريبي، ووصف بصري مختصر، وحوار ديلولو وكاجو. اجعل الحوار طبيعيًا وخفيفًا، وكل إفيه نابعًا من الموقف. لا تحوّل الحلقة إلى درس علوم. حافظ على تصاعد المحاولات الكوميدية، وعلى لحظة صمت كاجو لمدة ثانيتين عندما يفهم أن الغروب بعيد، بلا موسيقى أو حوار، ثم يعود للثقة المصطنعة. اختم بمطر الحمض وإفيه المظلتين. أدرج في النهاية ملاحظات علمية قصيرة فقط عند الضرورة.
"""
    ),
]

for round_name, instruction in rounds:
    round_answers = []
    for config in ROLES:
        prompt = f"""دورك: {config['role']}
تركيزك: {config['focus']}
المهمة: {round_name}
{instruction.format(focus=config['focus']) if '{focus}' in instruction else instruction}

المسودة وآراء المجلس حتى الآن:
{transcript[-24000:]}

اكتب النتيجة بالعربية المصرية الواضحة. لا تعرض تفكيرًا داخليًا. لا تذكر أنك نموذج ذكاء اصطناعي.
"""
        answer, error = request_model(config, prompt)
        if answer:
            transcript += (
                f"\n\n### {round_name} — {config['heading']}\n{answer}"
                f"\n\n**الموديل:** {config['provider']} / {config['model']}\n"
            )
            round_answers.append(config["role"])
            print(f"PASS | {round_name} | {config['model']}", flush=True)
        else:
            failures.append(f"{round_name} | {config['role']} | {error}")
            transcript += (
                f"\n\n### {round_name} — {config['heading']}\n"
                f"تعذر الحصول على رد صالح: {error}\n"
            )
            print(f"FAIL | {round_name} | {config['model']} | {error}", flush=True)
    print(f"ROUND_RESULT | {round_name} | {len(round_answers)}/3", flush=True)

if failures:
    transcript += "\n\n## حالة التشغيل\nالمجلس لم يكتمل بالكامل. الردود الناقصة موضحة أعلاه؛ لا تُعامل النتيجة كإجماع.\n"
    transcript += "\n".join("- " + item for item in failures)
else:
    transcript += """
## حالة التشغيل
اكتملت المراجعة المستقلة، وجولة النقاش، والنسخ النهائية المقترحة من الموديلات الثلاثة. هذه ثلاثة موديلات عبر مزودين اثنين (Google وCloudflare)، وليست ثلاثة مزودين مستقلين. لا يُعد اختلاف النسخ إجماعًا تلقائيًا؛ يجب اعتماد التوصيات المشتركة فقط، ثم تحرير نسخة واحدة نهائية.
<!-- COUNCIL_DONE -->
"""

COUNCIL_FILE.write_text(transcript + "\n", encoding="utf-8")
if failures:
    raise SystemExit(1)
