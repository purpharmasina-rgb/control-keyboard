import os
import sys
from pathlib import Path

import requests

API_KEY = os.environ.get("OPENROUTER_API_KEY", "").strip()
URL = "https://openrouter.ai/api/v1/chat/completions"
COUNCIL_FILE = Path("council.md")
DONE_MARKER = "<!-- COUNCIL_DONE -->"
REQUEST_TIMEOUT = (15, 90)


def fail(message):
    print(f"Error: {message}", file=sys.stderr)
    raise SystemExit(1)


if not API_KEY:
    fail("OPENROUTER_API_KEY is missing. Add it in Settings > Secrets and variables > Actions.")

if not COUNCIL_FILE.is_file():
    fail("council.md was not found in the repository root.")

current_content = COUNCIL_FILE.read_text(encoding="utf-8")
if current_content.strip().endswith(DONE_MARKER):
    print("الجلسة مكتملة بالفعل.")
    raise SystemExit(0)


def ask_model(model_id, role_name, role_instruction, context):
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }
    prompt = f"""
أنت الآن داخل غرفة المجلس العليا مع زميليك لمراجعة وتطوير الأفكار في هذا المشروع.
دورك: {role_name} - {role_instruction}
اقرأ محتوى الملف التالي بعناية، وإذا سبقك عضو آخر في الرد، ناقشه وطور كلامه بعمق ووضوح:

{context}
"""
    payload = {
        "model": model_id,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 1200,
    }

    try:
        response = requests.post(
            URL,
            headers=headers,
            json=payload,
            timeout=REQUEST_TIMEOUT,
        )
        if not response.ok:
            details = response.text[:1200]
            return f"⚠️ فشل {model_id}: HTTP {response.status_code}\n{details}"

        try:
            result = response.json()
        except ValueError:
            return f"⚠️ فشل {model_id}: استجابة غير صالحة بصيغة JSON."

        choices = result.get("choices")
        if not isinstance(choices, list) or not choices:
            error = result.get("error", result)
            return f"⚠️ فشل {model_id}: لم يرجع المزود إجابة صالحة.\n{str(error)[:1200]}"

        message = choices[0].get("message", {})
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, list):
            content = "\n".join(
                item.get("text", "") for item in content if isinstance(item, dict)
            )
        if not isinstance(content, str) or not content.strip():
            return f"⚠️ فشل {model_id}: الإجابة فارغة."

        return content.strip()

    except requests.Timeout:
        return f"⚠️ انتهت مهلة الاتصال مع {model_id} بعد 90 ثانية."
    except requests.RequestException as exc:
        return f"⚠️ تعذر الاتصال بـ {model_id}: {exc}"


models = [
    (
        "nvidia/nemotron-3-ultra-550b-a55b:free",
        "Nemotron (معماري التصميم والتجربة)",
        "ركز على تجربة المستخدم، البساطة، والابتكار البصري والعملي.",
        "🎨 رؤية Nemotron",
    ),
    (
        "baidu/ernie-5.5-flash-preview:free",
        "ERNIE (كبير المهندسين)",
        "افحص البنية الهندسية، اكتشف الثغرات، وناقش الرؤية السابقة بموضوعية.",
        "⚙️ رؤية ERNIE",
    ),
    (
        "google/gemma-4-31b-it:free",
        "Gemma (مهندس السيناريوهات غير المتوقعة)",
        "اجمع بين الرؤى السابقة، أضف زاوية إبداعية غير متوقعة، وضع خطة تنفيذ.",
        "🧠 رؤية Gemma",
    ),
]

updated_content = current_content.rstrip()
success_count = 0
for model_id, role_name, instruction, heading in models:
    reply = ask_model(model_id, role_name, instruction, updated_content)
    updated_content += f"\\n\\n### {heading}:\\n{reply}"
    if not reply.startswith("⚠️"):
        success_count += 1
        print(f"نجح {model_id}.")
    else:
        print(f"تعذر {model_id}: {reply[:300]}")

if success_count == len(models):
    updated_content += f"\\n\\n{DONE_MARKER}"
else:
    updated_content += f"\\n\\n<!-- COUNCIL_PARTIAL: {success_count}/{len(models)} -->"

COUNCIL_FILE.write_text(updated_content + "\\n", encoding="utf-8")
print(f"اكتملت المحاولة: {success_count}/{len(models)} موديلات نجحت.")
if success_count != len(models):
    raise SystemExit(1)
