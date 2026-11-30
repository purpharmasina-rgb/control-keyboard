import os
import sys
import time
import requests

TIMEOUT = (10, 90)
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
        "name": "Cloudflare Workers AI Free",
        "model": "@cf/zai-org/glm-4.7-flash",
        "key": "CLOUDFLARE_API_TOKEN",
        "account_key": "CLOUDFLARE_ACCOUNT_ID",
        "url": "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/@cf/zai-org/glm-4.7-flash",
        "kind": "cloudflare",
    },
    {
        "name": "SambaNova Cloud Free",
        "model": "gpt-oss-120b",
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
        if provider["kind"] == "cloudflare":
            account_id = os.getenv(provider["account_key"], "").strip()
            if not account_id:
                print(f"FAIL | {provider['name']} | missing secret {provider['account_key']}")
                continue
            headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
            url = provider["url"].format(account_id=account_id)
            payload = {"messages": [{"role": "user", "content": PROMPT}], "max_tokens": 100, "temperature": 0}
        elif provider["kind"] == "gemini":
            headers = {"x-goog-api-key": key, "Content-Type": "application/json"}
            payload = {
                "contents": [{"role": "user", "parts": [{"text": PROMPT}]}],
                "generationConfig": {"maxOutputTokens": 100, "temperature": 0},
            }
        else:
            headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
            url = provider["url"]
            payload = {
                "model": provider["model"],
                "messages": [{"role": "user", "content": PROMPT}],
                "max_tokens": 100,
                "temperature": 0,
            }
        if provider["kind"] == "gemini":
            url = provider["url"]
        response = None
        for attempt in range(3):
            response = requests.post(url, headers=headers, json=payload, timeout=TIMEOUT)
            if response.status_code not in (429, 500, 502, 503, 504) or attempt == 2:
                break
            retry_after = response.headers.get("Retry-After")
            delay = float(retry_after) if retry_after and retry_after.replace(".", "", 1).isdigit() else 8 * (attempt + 1)
            time.sleep(min(delay, 45))
        if not response.ok:
            print(f"FAIL | {provider['name']} | HTTP_{response.status_code}: {response.text[:240]}")
            continue
        data = response.json()
        if provider["kind"] == "cloudflare":
            result = data.get("result") or {}
            answer = result.get("response") or ""
            if not answer:
                choices = result.get("choices") or data.get("choices") or []
                message = (choices[0].get("message") or {}) if choices else {}
                answer = message.get("content", "")
            if not answer:
                errors = data.get("errors") or []
                print(f"FAIL | {provider['name']} | EMPTY_RESPONSE; result_keys={sorted(result.keys())}; errors={str(errors)[:240]}")
                continue
        elif provider["kind"] == "gemini":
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
