import os
import sys
import requests

API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
URL = "https://openrouter.ai/api/v1/chat/completions"
TIMEOUT = (10, 60)
PROMPT = "Reply with exactly: FREE_COUNCIL_MODEL_OK"
MODELS = [
    "nvidia/nemotron-3-ultra-550b-a55b:free",
    "nvidia/nemotron-3.5-lightning:free",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
]
passed = 0

if not API_KEY:
    print("FAIL | OPENROUTER_API_KEY | missing secret")
    sys.exit(1)

headers = {
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json",
    "HTTP-Referer": "https://github.com/purpharmasina-rgb/control-keyboard",
    "X-Title": "PurePharma Free Council Probe",
}

for model in MODELS:
    try:
        response = requests.post(
            URL,
            headers=headers,
            json={
                "model": model,
                "messages": [{"role": "user", "content": PROMPT}],
                "max_tokens": 80,
                "temperature": 0,
                "reasoning": {"enabled": False},
                "chat_template_kwargs": {"enable_thinking": False},
            },
            timeout=TIMEOUT,
        )
        if not response.ok:
            print(f"FAIL | {model} | HTTP_{response.status_code}: {response.text[:250]}")
            continue
        data = response.json()
        choices = data.get("choices") or []
        message = (choices[0].get("message") or {}) if choices else {}
        content = message.get("content", "")
        if isinstance(content, list):
            content = " ".join(p.get("text", "") for p in content if isinstance(p, dict))
        if not isinstance(content, str) or not content.strip():
            print(f"FAIL | {model} | EMPTY_RESPONSE")
            continue
        served = data.get("model", model)
        print(f"PASS | requested={model} | served={served} | response_received")
        passed += 1
    except (requests.RequestException, ValueError) as exc:
        print(f"FAIL | {model} | {type(exc).__name__}: {str(exc)[:180]}")

print(f"SUMMARY: {passed}/{len(MODELS)} free model endpoints passed.")
sys.exit(0 if passed == len(MODELS) else 1)
