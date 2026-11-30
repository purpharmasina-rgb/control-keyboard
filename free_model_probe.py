import os
import sys
import time
import requests

TIMEOUT = (10, 90)
PROMPT = "اكتب باللغة العربية جملة مفيدة لاختبار اتصال المجلس."
HEADERS_JSON = {"Content-Type": "application/json"}

def post_with_retry(url, headers, payload):
    last = None
    for attempt in range(3):
        last = requests.post(url, headers=headers, json=payload, timeout=TIMEOUT)
        if last.status_code not in (429, 500, 502, 503, 504) or attempt == 2:
            return last
        retry = last.headers.get("Retry-After", "")
        delay = float(retry) if retry.replace(".", "", 1).isdigit() else 8 * (attempt + 1)
        time.sleep(min(delay, 45))
    return last

def text_from(data, kind):
    if kind == "gemini":
        candidates = data.get("candidates") or []
        parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
        return " ".join(p.get("text", "") for p in parts if isinstance(p, dict))
    result = data.get("result") or data
    response = result.get("response")
    if isinstance(response, str) and response.strip():
        return response
    choices = result.get("choices") or data.get("choices") or []
    msg = (choices[0].get("message") or {}) if choices else {}
    for key in ("content", "reasoning_content", "reasoning"):
        value = msg.get(key)
        if isinstance(value, str) and value.strip():
            return value
        if isinstance(value, list):
            joined = " ".join(p.get("text", "") for p in value if isinstance(p, dict))
            if joined.strip():
                return joined
    return ""

passed = set()
tests = [
    ("Gemini 3.8 Flash", "gemini", "GEMINI_API_KEY", "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent"),
    ("Gemini 3.6 Flash fallback", "gemini", "GEMINI_API_KEY", "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.6-flash:generateContent"),
]
for label, kind, key_name, url in tests:
    key = os.getenv(key_name, "").strip()
    if not key:
        print(f"FAIL | {label} | missing secret {key_name}")
        continue
    try:
        headers = {**HEADERS_JSON, "x-goog-api-key": key}
        payload = {"contents":[{"role":"user","parts":[{"text":PROMPT}]}],"generationConfig":{"maxOutputTokens":100}}
        response = post_with_retry(url, headers, payload)
        if response.ok and text_from(response.json(), kind).strip():
            print(f"PASS | {label}")
            passed.add("Gemini")
        else:
            print(f"FAIL | {label} | HTTP_{response.status_code}: {response.text[:220]}")
    except Exception as exc:
        print(f"FAIL | {label} | {type(exc).__name__}: {str(exc)[:160]}")

account = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
cf_key = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
if not account or not cf_key:
    print("FAIL | Cloudflare | missing account ID or API token")
else:
    headers = {**HEADERS_JSON, "Authorization": f"Bearer {cf_key}"}
    for model in ("@cf/zai-org/glm-4.7-flash", "@cf/openai/gpt-oss-120b"):
        try:
            url = f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}"
            payload = {"messages":[{"role":"user","content":PROMPT}]}
            response = post_with_retry(url, headers, payload)
            if response.ok:
                data = response.json()
                answer = text_from(data, "cloudflare")
                if answer.strip():
                    print(f"PASS | Cloudflare | {model}")
                    passed.add("Cloudflare")
                else:
                    result = data.get("result") or {}
                    choices = result.get("choices") or []
                    msg = (choices[0].get("message") or {}) if choices else {}
                    print(f"FAIL | Cloudflare | {model} | empty text; message_keys={sorted(msg.keys())}; finish_reason={(choices[0].get('finish_reason') if choices else None)}")
            else:
                print(f"FAIL | Cloudflare | {model} | HTTP_{response.status_code}: {response.text[:220]}")
        except Exception as exc:
            print(f"FAIL | Cloudflare | {model} | {type(exc).__name__}: {str(exc)[:160]}")

groq_key = os.getenv("GROQ_API_KEY", "").strip()
if not groq_key:
    print("FAIL | Groq | missing secret GROQ_API_KEY")
else:
    try:
        headers = {**HEADERS_JSON, "Authorization": f"Bearer {groq_key}"}
        payload = {"model":"openai/gpt-oss-120b","messages":[{"role":"user","content":PROMPT}],"max_tokens":100}
        response = post_with_retry("https://api.groq.com/openai/v1/chat/completions", headers, payload)
        if response.ok and text_from(response.json(), "openai").strip():
            print("PASS | Groq | openai/gpt-oss-120b")
            passed.add("Groq")
        else:
            print(f"FAIL | Groq | HTTP_{response.status_code}: {response.text[:220]}")
    except Exception as exc:
        print(f"FAIL | Groq | {type(exc).__name__}: {str(exc)[:160]}")

print(f"SUMMARY: {len(passed)}/3 independent providers passed (Gemini, Cloudflare, Groq).")
sys.exit(0 if len(passed) == 3 else 1)
