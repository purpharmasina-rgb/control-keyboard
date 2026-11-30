import os
import requests

API_KEY = os.environ.get("OPENROUTER_API_KEY")
URL = "https://openrouter.ai/api/v1/chat/completions"
not API_KEY:
print("Error: API Key not found.")
exit(1)





with open("council.md", "r", encoding="utf-8") as f:
    current_content = f.read()

if current_content.strip().endswith("<!-- COUNCIL_DONE -->"):
    print("الجلسة مكتملة بالفعل.")
    exit(0)

def ask_model(model_id, role_name, role_instruction, context):
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }
    prompt = f"""
    أنت الآن داخل غرفة المجلس العليا مع زميليك لمراجعة وتطوير الأفكار في هذا المشروع.
    دورك: {role_name} - {role_instruction}
    اقرأ محتوى الملف التالي بعناية، وإذا سبقك عضو آخر في الرد، ناقشه وطور كلامه بعمق ووضوح:

    {context}
    """
    data = {
        "model": model_id,
        "messages": [{"role": "user", "content": prompt}]
    }
    res = requests.post(URL, headers=headers, json=data)
    res_json = res.json()
    if "choices" not in res_json:
        return f"⚠️ خطأ من المزود: {res_json}"
    return res_json["choices"][0]["message"]["content"]

gemini_reply = ask_model(
    "google/gemini-2.5-flash",
    "Gemini (معماري التصميم والتجربة)",
    "ركز على تجربة المستخدم، البساطة، والابتكار البصري والعملي.",
    current_content
)
updated_content = current_content + f"\n\n### 🎨 رؤية Gemini:\n{gemini_reply}"

claude_reply = ask_model(
    "anthropic/claude-3.5-sonnet",
    "Claude (كبير المهندسين)",
    "افحص البنية الهندسية، اكتشف الثغرات، وناقش رؤية Gemini بموضوعية.",
    updated_content
)
updated_content += f"\n\n### ⚙️ رؤية Claude:\n{claude_reply}"

gpt_reply = ask_model(
    "openai/gpt-4o",
    "ChatGPT (مهندس السيناريوهات غير المتوقعة)",
    "اجمع بين رؤية Gemini و Claude، أضف زاوية إبداعية غير متوقعة، وضع خطة تنفيذ.",
    updated_content
)
updated_content += f"\n\n### 🧠 رؤية ChatGPT:\n{gpt_reply}\n\n<!-- COUNCIL_DONE -->"

with open("council.md", "w", encoding="utf-8") as f:
    f.write(updated_content)
