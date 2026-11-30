import os
import sys
import time
from pathlib import Path

import requests

API_KEY = os.environ.get("OPENROUTER_API_KEY", "").strip()
URL = "https://openrouter.ai/api/v1/chat/completions"
COUNCIL_FILE = Path("council.md")
DONE_MARKER = "<!-- COUNCIL_DONE -->"
PARTIAL_MARKER = "<!-- COUNCIL_PARTIAL:"
TIMEOUT = (15, 120)
PROVEN_FALLBACK = "nvidia/nemotron-3-ultra-550b-a55b:free"
SESSION = requests.Session()


def fail(message):
    print(f"Error: {message}", file=sys.stderr)
    raise SystemExit(1)


if not API_KEY:
    fail("OPENROUTER_API_KEY is missing.")
if not COUNCIL_FILE.is_file():
    fail("council.md was not found.")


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
        meta_markers = ("the user wants me", "key instructions:", "let me ", "i need to ", "i should ", "my chain of thought", "here is my plan", "here's my plan")
        if any(marker in answer.lower() for marker in meta_markers):
            return ""
        return answer
    # Some reasoning models put their useful response in a separate field.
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
        "X-Title": "PurePharma AI Council",
    }
    payload = {
        "model": model_id,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 1200,
        "temperature": 0.7,
    }
    response = SESSION.post(URL, headers=headers, json=payload, timeout=TIMEOUT)
    if not response.ok:
        return "", f"HTTP {response.status_code}: {response.text[:500]}"
    try:
        result = response.json()
    except ValueError:
        return "", "Invalid JSON response"
    answer = extract_answer(result)
    if not answer:
        choice = (result.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        return "", "Empty assistant output; fields=" + ",".join(sorted(message.keys()))
    return answer, ""


def ask_role(role, instruction, context, preferred_models):
    prompt = f"""أنت عضو مستقل في غرفة المجلس العليا للابتكار.
مهمتك ودورك: {role}
تعليماتك: {instruction}

حلل الفكرة والآراء السابقة، وقدّم رأيًا عمليًا محددًا بالعربية المصرية/العربية الواضحة.
لا تكرر كلام الأعضاء السابقين. أضف قرارات أو حلولًا قابلة للتنفيذ، واذكر المخاطر والمفاضلات.
مهم جدًا: أخرج الإجابة النهائية فقط. لا تعرض خطوات تفكيرك أو التخطيط أو ملاحظاتك عن كتابة الرد، ولا تذكر أنك نموذج أو أنك تكمل إجابة سابقة.
اجعل إجابتك مركزة وغنية، في حدود 500-700 كلمة كحد أقصى.

سياق الجلسة:
{context[-14000:]}
"""
    tried = []
    candidates = []
    for model in preferred_models + [PROVEN_FALLBACK, "openrouter/free",
                                     "nvidia/nemotron-3.5-lightning:free",
                                     "recursive/flint-v1.0:free",
                                     "particle-ai/particle-1:free"]:
        if model not in candidates:
            candidates.append(model)

    for model_id in candidates:
        for attempt in range(2):
            try:
                answer, error = ask_once(model_id, prompt)
            except requests.Timeout:
                answer, error = "", "Request timeout"
            except requests.RequestException as exc:
                answer, error = "", str(exc)[:400]
            if answer:
                print(f"نجح دور {role} باستخدام {model_id}.", flush=True)
                return answer, model_id
            tried.append(f"{model_id}: {error}")
            # Brief retry for temporary upstream/provider throttling.
            if "429" in error and attempt == 0:
                time.sleep(4)
                continue
            break
    return "", " | ".join(tried[-5:])


current = COUNCIL_FILE.read_text(encoding="utf-8")
if DONE_MARKER in current:
    print("جلسة المجلس مكتملة بالفعل؛ لا توجد إعادة تشغيل.")
    raise SystemExit(0)

# Strip results from a previous partial attempt so the council does not debate error logs.
base = current.split("### 🎨 رؤية", 1)[0].split("<!-- COUNCIL_PARTIAL:", 1)[0].rstrip()
roles = [
    (
        "المعماري الإبداعي وتجربة المستخدم",
        "اكتشف فرصة ابتكار كبيرة، وصغ تجربة استخدام مختلفة وقابلة للتطبيق.",
        ["nvidia/nemotron-3-ultra-550b-a55b:free"],
        "🎨 رؤية المعماري الإبداعي",
    ),
    (
        "كبير المهندسين ومراجع المعمارية",
        "حوّل الفكرة إلى بنية تقنية، وحدد المكونات والبيانات والخصوصية والمخاطر وخطة بناء واقعية.",
        ["baidu/ernie-5.5-flash-preview:free", "nvidia/nemotron-3.5-lightning:free"],
        "⚙️ الرؤية الهندسية",
    ),
    (
        "استراتيجي المنتج وناقد السيناريوهات",
        "اختبر الفكرة ضد الاستخدام الحقيقي والمنافسة والقيود، ثم اقترح خطة MVP ومقاييس نجاح.",
        ["google/gemma-4-31b-it:free", "recursive/flint-v1.0:free"],
        "🧠 رؤية استراتيجية المنتج",
    ),
]

transcript = base
successes = []
failures = []
for role, instruction, preferred, heading in roles:
    answer, used_model = ask_role(role, instruction, transcript, preferred)
    if answer:
        transcript += f"\n\n### {heading}\n{answer}\n\n**الموديل المنفذ:** {used_model}"
        successes.append((role, used_model))
    else:
        transcript += f"\n\n### {heading}\nتعذر الحصول على رد بعد تجربة البدائل: {used_model}"
        failures.append(role)

if not failures:
    transcript += f"\n\n{DONE_MARKER}"
    status = "اكتمل المجلس: 3/3 أدوار."
else:
    transcript += f"\n\n<!-- COUNCIL_PARTIAL: {len(successes)}/3 -->"
    status = f"نتيجة جزئية: {len(successes)}/3 أدوار؛ المتعذر: {', '.join(failures)}"

COUNCIL_FILE.write_text(transcript + "\n", encoding="utf-8")
print(status, flush=True)
if failures:
    raise SystemExit(1)
