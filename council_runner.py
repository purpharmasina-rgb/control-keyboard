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
TIMEOUT = (10, 45)
SESSION = requests.Session()

# Every requested endpoint below is explicitly free on OpenRouter.
# Fallbacks are also free-only; no paid model or credit-based routing is used.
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
            "baidu/ernie-5.5-flash-preview:free",
            "recursive/flint-v1.0:free",
            "nvidia/nemotron-3.5-lightning:free",
            "particle-ai/particle-1:free",
            "openrouter/free",
        ],
    },
    {
        "role": "استراتيجي المنتج وناقد السيناريوهات",
        "instruction": "اختبر الفكرة ضد الاستخدام الحقيقي والمنافسة والقيود، ثم اقترح خطة MVP ومقاييس نجاح.",
        "heading": "🧠 رؤية استراتيجية المنتج",
        "models": [
            "particle-ai/particle-1:free",
            "google/gemma-4-31b-it:free",
            "nvidia/nemotron-3.5-super-vl:free",
            "recursive/flint-v1.0:free",
            "openrouter/free",
        ],
    },
]

META_MARKERS = (
    "we need to produce", "need to produce", "let's craft", "lets craft",
    "let's draft", "lets draft", "now check", "word count",
    "need mention", "must act as", "we need answer", "i need to",
    "we should", "let me", "chain of thought", "internal reasoning",
    "final only", "the user asked", "the user wants", "proceed:",
    "let's write", "lets write", "here is the plan", "here's the plan",
    "write in arabic", "around 500 words", "check word count",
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
    # Council output must be an actual Arabic opinion, not English drafting notes.
    arabic_chars = len(re.findall(r"[\u0600-\u06FF]", answer))
    if arabic_chars < 80 or len(answer) < 250:
        return ""
    return answer


def ask_once(model_id, prompt, role, instruction):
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
                    "أنت عضو متخصص في مجلس ابتكار. اكتب الإجابة النهائية بالعربية فقط. "
                    "لا تكتب خطة أو ملاحظات تحضيرية أو تعليمات للمحرر. لا تعرض التفكير الداخلي. "
                    "ابدأ مباشرة بالرأي والتحليل والقرارات العملية."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        "max_tokens": 1400,
        "temperature": 0.3,
    }
    response = SESSION.post(URL, headers=headers, json=payload, timeout=TIMEOUT)
    if not response.ok:
        return "", "", f"HTTP {response.status_code}: {response.text[:300]}"
    try:
        result = response.json()
    except ValueError:
        return "", "", "Invalid JSON response"
    answer = extract_answer(result)
    served_model = str(result.get("model") or model_id)
    if not answer:
        return "", served_model, "Rejected empty, short, non-Arabic, or meta/planning output"
    return answer, served_model, ""


def ask_role(config, context, used_models):
    prompt = f"""دورك: {config['role']}
مهمتك: {config['instruction']}

قدّم رأيًا مستقلًا نهائيًا بالعربية الواضحة، لا يقل عن 250 حرفًا.
حلل الفكرة، وأضف قرارات عملية ومخاطر ومفاضلات قابلة للتنفيذ.
لا تكرر الأعضاء السابقين. لا تكتب أي ملاحظات عن كيفية إعداد الإجابة أو صياغتها.

سياق الجلسة:
{context[-10000:]}
"""
    errors = []
    for model_id in config["models"]:
        if model_id != "openrouter/free" and model_id in used_models:
            continue
        for attempt in range(2):
            try:
                answer, served_model, error = ask_once(
                    model_id, prompt, config["role"], config["instruction"]
                )
            except requests.Timeout:
                answer, served_model, error = "", model_id, "Request timeout"
            except requests.RequestException as exc:
                answer, served_model, error = "", model_id, str(exc)[:220]
            if answer and served_model not in used_models:
                print(f"PASS | {config['role']} | {served_model}", flush=True)
                return answer, served_model, ""
            if answer and served_model in used_models:
                error = f"Duplicate served model rejected: {served_model}"
            errors.append(f"{model_id}: {error}")
            if "429" in error and attempt == 0:
                time.sleep(4)
                continue
            break
    return "", "", " | ".join(errors[-5:])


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
