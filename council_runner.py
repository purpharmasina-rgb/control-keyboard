import os
import sys
import time
from pathlib import Path

import requests

API_KEY = os.environ.get("OPENROUTER_API_KEY", "").strip()
URL = "https://openrouter.ai/api/v1/chat/completions"
COUNCIL_FILE = Path("council.md")
DONE_MARKER = "<!-- COUNCIL_DONE -->"
PARTIAL_PREFIX = "<!-- COUNCIL_PARTIAL:"
TIMEOUT = (15, 150)
SESSION = requests.Session()

# All entries below are OpenRouter free endpoints (or its free-only router).
# No paid model IDs, credit fallback, or silent provider substitution.
ROLES = [
    {
        "role": "المعماري الإبداعي وتجربة المستخدم",
        "instruction": "اكتشف فرصة ابتكار كبيرة، وصغ تجربة استخدام مختلفة وقابلة للتطبيق.",
        "heading": "🎨 رؤية المعماري الإبداعي",
        "models": [
            "nvidia/nemotron-3-ultra-550b-a55b:free",
            "nvidia/nemotron-3.5-lightning:free",
            "nvidia/nemotron-3.5-super-vl:free",
            "openrouter/free",
        ],
    },
    {
        "role": "كبير المهندسين ومراجع المعمارية",
        "instruction": "حوّل الفكرة إلى بنية تقنية، وحدد المكونات والبيانات والخصوصية والمخاطر وخطة بناء واقعية.",
        "heading": "⚙️ الرؤية الهندسية",
        "models": [
            "baidu/ernie-5.5-flash-preview:free",
            "recursive/flint-v1.0:free",
            "particle-ai/particle-1:free",
            "openrouter/free",
        ],
    },
    {
        "role": "استراتيجي المنتج وناقد السيناريوهات",
        "instruction": "اختبر الفكرة ضد الاستخدام الحقيقي والمنافسة والقيود، ثم اقترح خطة MVP ومقاييس نجاح.",
        "heading": "🧠 رؤية استراتيجية المنتج",
        "models": [
            "google/gemma-4-31b-it:free",
            "google/gemma-4-26b-a4b-it:free",
            "liquid/lfm-3-1.7b:free",
            "openrouter/free",
        ],
    },
]


def fail(message):
    print(f"Error: {message}", file=sys.stderr)
    raise SystemExit(1)


def extract_answer(result):
    choices = result.get("choices")
    if not isinstance(choices, list) or not choices:
        return ""
    message = choices[0].get("message") or {}
    content = message.get("content")
    if isinstance(content, list):
        content = "\n".join(
            part.get("text", "") for part in content if isinstance(part, dict)
        )
    if isinstance(content, str) and content.strip():
        answer = content.strip()
        meta_markers = (
            "the user wants me", "key instructions:", "let me ",
            "i need to ", "i should ", "my chain of thought",
            "here is my plan", "here's my plan",
        )
        if not any(marker in answer.lower() for marker in meta_markers):
            return answer
    for key in ("reasoning", "refusal"):
        value = message.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def ask_once(model_id, prompt):
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/purpharmasina-rgb/control-keyboard",
        "X-Title": "PurePharma AI Council - Free Models",
    }
    payload = {
        "model": model_id,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 1400,
        "temperature": 0.4,
    }
    response = SESSION.post(URL, headers=headers, json=payload, timeout=TIMEOUT)
    if not response.ok:
        return "", "", f"HTTP {response.status_code}: {response.text[:350]}"
    try:
        result = response.json()
    except ValueError:
        return "", "", "Invalid JSON response"
    answer = extract_answer(result)
    served_model = str(result.get("model") or model_id)
    if not answer:
        choice = (result.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        return "", served_model, "Empty assistant output; fields=" + ",".join(sorted(message.keys()))
    return answer, served_model, ""


def ask_role(config, context, used_models):
    prompt = f"""أنت عضو مستقل في غرفة المجلس العليا للأفكار والابتكار.
دورك: {config['role']}
مهمتك: {config['instruction']}

حلل الفكرة وقدّم رأيًا عمليًا محددًا بالعربية الواضحة.
لا تكرر كلام الأعضاء السابقين. أضف قرارات قابلة للتنفيذ، واذكر المخاطر والمفاضلات.
أخرج الإجابة النهائية فقط، دون عرض خطوات التفكير الداخلية أو التخطيط.
اجعل الرد مركزًا وغنيًا، في حدود 500 كلمة.

سياق الجلسة:
{context[-12000:]}
"""
    errors = []
    for model_id in config["models"]:
        if model_id != "openrouter/free" and model_id in used_models:
            continue
        for attempt in range(2):
            try:
                answer, served_model, error = ask_once(model_id, prompt)
            except requests.Timeout:
                answer, served_model, error = "", model_id, "Request timeout"
            except requests.RequestException as exc:
                answer, served_model, error = "", model_id, str(exc)[:250]
            if answer and served_model not in used_models:
                print(f"PASS | {config['role']} | {served_model}", flush=True)
                return answer, served_model, ""
            if answer and served_model in used_models:
                error = f"Duplicate served model rejected: {served_model}"
            errors.append(f"{model_id}: {error}")
            if "429" in error and attempt == 0:
                time.sleep(5)
                continue
            break
    return "", "", " | ".join(errors[-4:])


if not API_KEY:
    fail("OPENROUTER_API_KEY is missing.")
if not COUNCIL_FILE.is_file():
    fail("council.md was not found.")

current = COUNCIL_FILE.read_text(encoding="utf-8")
# Always start a fresh session from the proposal. A previous DONE marker must
# never suppress a newly requested council run.
base = current.split("### 🎨 رؤية المعماري الإبداعي", 1)[0]
base = base.split(PARTIAL_PREFIX, 1)[0].rstrip()
if not base:
    fail("The council proposal is empty.")

transcript = base
successes = []
failures = []
used_models = set()

for config in ROLES:
    answer, served_model, error = ask_role(config, transcript, used_models)
    if answer:
        used_models.add(served_model)
        transcript += (
            f"\n\n### {config['heading']}\n{answer}"
            f"\n\n**الموديل المنفذ فعليًا:** {served_model}"
        )
        successes.append((config["role"], served_model))
    else:
        transcript += (
            f"\n\n### {config['heading']}\n"
            f"تعذر الحصول على رد من أي موديل مجاني متاح لهذا الدور.\n"
            f"**تفاصيل الفشل:** {error}"
        )
        failures.append(config["role"])

if len(successes) == len(ROLES):
    transcript += f"\n\n{DONE_MARKER}"
    print("COUNCIL_COMPLETE: 3/3 distinct free-model responses.", flush=True)
else:
    transcript += f"\n\n{PARTIAL_PREFIX} {len(successes)}/3 -->"
    print(
        f"COUNCIL_INCOMPLETE: {len(successes)}/3; failed roles: "
        + ", ".join(failures),
        flush=True,
    )

COUNCIL_FILE.write_text(transcript + "\n", encoding="utf-8")
if failures:
    raise SystemExit(1)
