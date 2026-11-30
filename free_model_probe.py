import json
import os
import sys
import requests

TIMEOUT = (10, 45)
PROMPT = "Reply with exactly: MODEL_CONNECTION_OK"
results = []

def record(name, ok, detail):
    results.append({"model": name, "ok": ok, "detail": detail})
    print(("PASS" if ok else "FAIL") + " | " + name + " | " + detail, flush=True)

def gemini_probe():
    key = os.getenv("GEMINI_API_KEY", "").strip()
    model = "gemini-2.5-flash"
    if not key:
        record(model, False, "MISSING_SECRET:GEMINI_API_KEY")
        return
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    try:
        r = requests.post(url, params={"key": key}, json={
            "contents": [{"parts": [{"text": PROMPT}]}],
            "generationConfig": {"maxOutputTokens": 24, "temperature": 0}
        }, timeout=TIMEOUT)
        if not r.ok:
            record(model, False, f"HTTP_{r.status_code}: {r.text[:220]}")
            return
        data = r.json()
        text = "".join(p.get("text", "") for c in data.get("candidates", [])
                       for p in c.get("content", {}).get("parts", []))
        record(model, bool(text.strip()), "response_received" if text.strip() else "EMPTY_RESPONSE")
    except requests.RequestException as e:
        record(model, False, "NETWORK_ERROR:" + str(e)[:180])

def electronhub_probe(model):
    key = os.getenv("ELECTRONHUB_API_KEY", "").strip()
    if not key:
        record(model, False, "MISSING_SECRET:ELECTRONHUB_API_KEY")
        return
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    base = "https://api.electronhub.ai/v1"
    try:
        catalog = requests.get(base + "/models", headers=headers, timeout=TIMEOUT)
        if not catalog.ok:
            record(model, False, f"CATALOG_HTTP_{catalog.status_code}: {catalog.text[:180]}")
            return
        entries = catalog.json().get("data", [])
        ids = {item.get("id") for item in entries if isinstance(item, dict)}
        if model not in ids:
            record(model, False, "MODEL_ID_NOT_IN_ACCOUNT_CATALOG")
            return
        r = requests.post(base + "/chat/completions", headers=headers, json={
            "model": model,
            "messages": [{"role": "user", "content": PROMPT}],
            "max_tokens": 24,
            "temperature": 0
        }, timeout=TIMEOUT)
        if not r.ok:
            record(model, False, f"INFERENCE_HTTP_{r.status_code}: {r.text[:220]}")
            return
        data = r.json()
        content = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
        record(model, bool(content and str(content).strip()),
               "response_received" if content and str(content).strip() else "EMPTY_RESPONSE")
    except (requests.RequestException, ValueError) as e:
        record(model, False, "REQUEST_ERROR:" + str(e)[:180])

gemini_probe()
electronhub_probe("gpt-4o")
electronhub_probe("claude-sonnet-4-6")

passed = sum(1 for x in results if x["ok"])
print(f"SUMMARY: {passed}/3 exact model endpoints passed.", flush=True)
if passed != 3:
    sys.exit(1)
