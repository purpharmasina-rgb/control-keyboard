import os
import re
import sys
import time
from pathlib import Path

import requests

API_KEY = os.environ.get("OPENROUTER_API_KEY", "").strip()
URL = "https://openrouter.ai/api/v1/chat/completions"
COUNCIL_FILE = Path("council.md")
DONE_MARKER = "<!-- COUNCIL_DONE -->"
PARTIAL_PREFIX = "<!-- COUNCIL_PARTIAL:"
TIMEOUT = (10, 25)
SESSION = requests.Session()

# All model IDs are explicitly free OpenRouter endpoints.
ROLES = [
    {
        "role": "المعماري الإبداعي وتجربة المستخدم",
        "instruction": "اكتشف فرصة ابتكار كبيرة، وصغ تجربة استخدام مختلفة وقابلة للتطبيق.",
        "heading": "🎨 رؤية المعماري الإبداعي",
        "models": [
            "nvidia/nemotron-3-ultra-550b-a55b:free",
            "nvidia/nemotron-3.5-lightning:free",
            "nvidia/nemotron-3.5-super-vl:free",
            "particle-ai/particle-1:free",
            "openrouter/free",
        ],
    },
    {
        "role": "كبير المهندسين ومراجع المعمارية",
        "instruction": "حوّل الفكرة إلى بنية تقنية، وحدد المكونات والبيانات والخصوصية والمخاطر وخطة بناء واقعية.",
        "heading": "⚙️ الرؤية الهندسية",
        "models": [
            "nvidia/nemotron-3.5-lightning:free",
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
            "inclusionai/ling-3.2-flash:free",
            "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
            "particle-ai/particle-1:free",
            "nvidia/nemotron-3.5-super-vl:free",
            "recursive/flint-v1.0:free",
            "openrouter/free",
        ],
    },
]

META_MARKERS = (
    "we need to produce", "need to produce", "let's craft", "lets craft",
    "let's draft", "lets draft", "now check", "word count", "need mention",
    "must act as", "we need answer", "we need to write", "we need to respond",
    "i should answer", "i need to", "we should", "let me", "chain of thought",
    "internal reasoning", "final only", "the user asked", "the user wants",
    "proceed:", "let's write", "lets write", "here is the plan",
    "here's the plan", "write in arabic", "around 500 words",
    "check word count", "سأقوم بكتابة", "سأكتب الإجابة",
    "يجب أن أقدم", "دعني أصوغ", "أحتاج إلى كتابة", "الآن سأكتب",
    "سأقوم بصياغة",
)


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
    if not isinstance(content, str) or not content.strip():
        return ""
    answer = content.strip()
    lowered = answer.lower()
    if any(marker in lowered for marker in META_MARKERS):
        return ""
    arabic_chars = len(re.findall(r"[\u0600-\u06FF]", answer))
    if arabic_chars < 40 or len(answer) < 120:
        return ""
    return answer


def ask_once(model_id, prompt):
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/purpharmasina-rgb/control-keyboard",
        "X-Title": "PurePharma AI Council - Free Models",
    }
    payload = {
        "model": model_id,
        "messages": [
            {
                "role": "system",
                "content": (
                    "أنت عضو متخصص في مجلس ابتكار. اكتب الرأي النهائي بالعربية فقط. "
                    "لا تكتب خطة صياغة أو ملاحظات تحضيرية أو تعليمات للمحرر. "
                    "لا تعرض التفكير الداخلي. ابدأ مباشرة بالرأي والتحليل والقرارات."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        "max_tokens": 900,
        "temperature": 0.3,
    }
    if model_id == "inclusionai/ling-3.2-flash:free":
        payload["reasoning"] = {"enabled": False}
    # Continue using the same OpenAI-compatible request shape.
    response = SESSION.post(URL, headers=headers, json=payload, timeout=TIMEOUT)
    if not response.ok:
        return "", "", f"HTTP {response.status_code}: {response.text[:260]}"
    try:
        result = response.json()
    except ValueError:
        return "", "", "Invalid JSON response"
    answer = extract_answer(result)
    served_model = str(result.get("model") or model_id)
    if not answer:
        choice = (result.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        content = message.get("content") or ""
        if isinstance(content, list):
            content = " ".join(p.get("text", "") for p in content if isinstance(p, dict))
        sample = str(content)[:90].replace("\\n", " ")
        return "", served_model, f"Rejected output quality; sample={sample!r}"
    return answer, served_model, ""


def ask_role(config, context, used_models):
    prompt = f"""دورك: {config['role']}
مهمتك: {config['instruction']}

قدّم رأيًا مستقلًا نهائيًا بالعربية الواضحة في 250 إلى 350 كلمة.
حلل الفكرة، وأضف قرارات عملية ومخاطر ومفاضلات قابلة للتنفيذ.
لا تكرر الأعضاء السابقين. لا تكتب ملاحظات عن كيفية إعداد الإجابة أو صياغتها.

سياق الجلسة:
{context[-7000:]}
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
                answer, served_model, error = "", model_id, str(exc)[:180]
            if answer and served_model not in used_models:
                print(f"PASS | {config['role']} | {served_model}", flush=True)
                return answer, served_model, ""
            if answer and served_model in used_models:
                error = f"Duplicate served model rejected: {served_model}"
            errors.append(f"{model_id}: {error}")
            if "429" in error and attempt == 0:
                time.sleep(3)
                continue
            break
    return "", "", " | ".join(errors[-6:])


if not API_KEY:
    fail("OPENROUTER_API_KEY is missing.")
if not COUNCIL_FILE.is_file():
    fail("council.md was not found.")

current = COUNCIL_FILE.read_text(encoding="utf-8")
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
            f"\\n\\n### {config['heading']}\\n{answer}"
            f"\\n\\n**الموديل المنفذ فعليًا:** {served_model}"
        )
        successes.append((config["role"], served_model))
    else:
        transcript += (
            f"\\n\\n### {config['heading']}\\n"
            "لم يجتز أي موديل مجاني لهذا الدور فحص جودة الإجابة؛ لم نعتمد ردًا غير صالح.\\n"
            f"**تفاصيل الفشل:** {error}"
        )
        failures.append(config["role"])

if len(successes) == len(ROLES):
    transcript += f"\\n\\n{DONE_MARKER}"
    print("COUNCIL_COMPLETE: 3/3 distinct free-model responses passed quality checks.", flush=True)
else:
    transcript += f"\\n\\n{PARTIAL_PREFIX} {len(successes)}/3 -->"
    print(
        f"COUNCIL_INCOMPLETE: {len(successes)}/3; failed roles: "
        + ", ".join(failures),
        flush=True,
    )

COUNCIL_FILE.write_text(transcript + "\\n", encoding="utf-8")
if failures:
    raise SystemExit(1)

    }
    response = SESSION.post(URL, headers=headers, json=payload, timeout=TIMEOUT)
    if not response.ok:
        return "", "", f"HTTP {response.status_code}: {response.text[:260]}"
    try:
        result = response.json()
    except ValueError:
        return "", "", "Invalid JSON response"
    answer = extract_answer(result)
    served_model = str(result.get("model") or model_id)
    if not answer:
        choice = (result.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        content = message.get("content") or ""
        if isinstance(content, list):
            content = " ".join(p.get("text", "") for p in content if isinstance(p, dict))
        sample = str(content)[:90].replace("\n", " ")
        return "", served_model, f"Rejected output quality; sample={sample!r}"
    return answer, served_model, ""


def ask_role(config, context, used_models):
    prompt = f"""دورك: {config['role']}
مهمتك: {config['instruction']}

قدّم رأيًا مستقلًا نهائيًا بالعربية الواضحة في 250 إلى 350 كلمة.
حلل الفكرة، وأضف قرارات عملية ومخاطر ومفاضلات قابلة للتنفيذ.
لا تكرر الأعضاء السابقين. لا تكتب ملاحظات عن كيفية إعداد الإجابة أو صياغتها.

سياق الجلسة:
{context[-7000:]}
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
                answer, served_model, error = "", model_id, str(exc)[:180]
            if answer and served_model not in used_models:
                print(f"PASS | {config['role']} | {served_model}", flush=True)
                return answer, served_model, ""
            if answer and served_model in used_models:
                error = f"Duplicate served model rejected: {served_model}"
            errors.append(f"{model_id}: {error}")
            if "429" in error and attempt == 0:
                time.sleep(3)
                continue
            break
    return "", "", " | ".join(errors[-6:])


if not API_KEY:
    fail("OPENROUTER_API_KEY is missing.")
if not COUNCIL_FILE.is_file():
    fail("council.md was not found.")

current = COUNCIL_FILE.read_text(encoding="utf-8")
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
            "لم يجتز أي موديل مجاني لهذا الدور فحص جودة الإجابة؛ لم نعتمد ردًا غير صالح.\n"
            f"**تفاصيل الفشل:** {error}"
        )
        failures.append(config["role"])

if len(successes) == len(ROLES):
    transcript += f"\n\n{DONE_MARKER}"
    print("COUNCIL_COMPLETE: 3/3 distinct free-model responses passed quality checks.", flush=True)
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
