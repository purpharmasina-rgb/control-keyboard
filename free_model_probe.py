import os
import sys
import requests

TIMEOUT = (10, 45)
PROMPT = "اكتب باللغة العربية جملة مفيدة لاختبار اتصال المجلس، ولا تكتب أي شرح تقني."
PROVIDERS = [
    {
        "name": "Google Gemini API Free",
        "model": "gemini-3.8-flash",
        "key": "GEMINI_API_KEY",
        "url": "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent",
        "kind": "gemini",
    },
    {
        "name": "Groq Free",
        "model": "openai/gpt-oss-120b",
        "key": "GROQ_API_KEY",
        "url": "https://api.groq.com/openai/v1/chat/completions",
        "kind": "openai",
    },
    {
        "name": "SambaNova Cloud Free",
        "model": "DeepSeek-V3.1",
        "key": "SAMBANOVA_API_KEY",
        "url": "https://api.sambanova.ai/v1/chat/completions",
        "kind": "openai",
    },
]

passed = 0
for provider in PROVIDERS:
    key = os.getenv(provider["key"], "").strip()
    if not key:
        print(f"FAIL | {provider['name']} | missing secret {provider['key']}")
        continue
    try:
        if provider["kind"] == "gemini":
            headers = {"x-goog-api-key": key, "Content-Type": "application/json"}
            payload = {
                "contents": [{"role": "user", "parts": [{"text": PROMPT}]}],
                "generationConfig": {"maxOutputTokens": 100, "temperature": 0},
            }
        else:
            headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
            payload = {
                "model": provider["model"],
                "messages": [{"role": "user", "content": PROMPT}],
                "max_tokens": 100,
                "temperature": 0,
            }
        response = requests.post(provider["url"], headers=headers, json=payload, timeout=TIMEOUT)
        if not response.ok:
            print(f"FAIL | {provider['name']} | HTTP_{response.status_code}: {response.text[:200]}")
            continue
        data = response.json()
        if provider["kind"] == "gemini":
            candidates = data.get("candidates") or []
            parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
            answer = " ".join(p.get("text", "") for p in parts if isinstance(p, dict))
        else:
            choices = data.get("choices") or []
            message = (choices[0].get("message") or {}) if choices else {}
            answer = message.get("content", "")
            if isinstance(answer, list):
                answer = " ".join(p.get("text", "") for p in answer if isinstance(p, dict))
        if not isinstance(answer, str) or not answer.strip():
            print(f"FAIL | {provider['name']} | EMPTY_RESPONSE")
            continue
        print(f"PASS | {provider['name']} | model={provider['model']} | response_received")
        passed += 1
    except (requests.RequestException, ValueError) as exc:
        print(f"FAIL | {provider['name']} | {type(exc).__name__}: {str(exc)[:180]}")

print(f"SUMMARY: {passed}/{len(PROVIDERS)} free provider endpoints passed.")
sys.exit(0 if passed == len(PROVIDERS) else 1)
