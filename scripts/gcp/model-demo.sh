#!/usr/bin/env bash
# Show-and-tell against the Cloud Run deployment, in the Gemini format BOS's Brain uses.
# Google's identity token (Authorization) gets past Cloud Run's IAM; the gateway key
# (x-goog-api-key) gets past the gateway. Neither is printed.
#   scripts/gcp/model-demo.sh          (make gcp-model-demo)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
url=$(cd "$ROOT/envs/bos/gcp-model" && terraform output -raw url)
key_file="$ROOT/llmops/.cache/gcp-demo-key"
[[ -f "$key_file" ]] || { echo "no demo key: run make gcp-model-release"; exit 1; }
URL="$url" KEY="$(cat "$key_file")" TOKEN="$(gcloud auth print-identity-token)" \
  "$ROOT/llmops/.venv/bin/python" - <<'PY'
import os, time, httpx
url, key, token = os.environ["URL"], os.environ["KEY"], os.environ["TOKEN"]
H = {"authorization": f"Bearer {token}", "x-goog-api-key": key}
SYS = ("You label financial news headlines for a sales team. Reply with exactly one word: "
       "bearish (bad news for the company or market), bullish (good news) or neutral.")
c = httpx.Client(timeout=300)
print(f"service: {url}")
t = time.time(); r = c.get(f"{url}/health/ready", headers=H)
print(f"ready: {r.status_code} {r.json().get('models')} ({time.time()-t:.1f}s)\n")

def ask(model, text, **cfg):
    body = {"systemInstruction": {"parts": [{"text": SYS}]},
            "contents": [{"role": "user", "parts": [{"text": text}]}],
            "generationConfig": {"temperature": 0, "maxOutputTokens": 16}}
    body.update(cfg)
    t = time.time()
    r = c.post(f"{url}/v1beta/models/{model}:generateContent", headers=H, json=body)
    return r, (time.time() - t) * 1000

headlines = ["Acme Corp beats estimates and raises full-year guidance",
             "Globex shares slide after regulator opens probe into accounting",
             "Initech CEO to speak at industry conference next week"]
for model in ("bos-finsent-ft", "bos-finsent-base"):
    for h in headlines:
        r, ms = ask(model, h)
        ans = r.json()["candidates"][0]["content"]["parts"][0].get("text", "").strip() if r.status_code == 200 else r.text[:80]
        print(f"  {model:17} {ms:6.0f} ms  {ans!r:12} <- {h}")
    print()

tool = {"functionDeclarations": [{"name": "search_news", "description": "Search recent news about a company",
        "parameters": {"type": "OBJECT", "properties": {"company": {"type": "STRING"}}, "required": ["company"]}}]}
for model in ("bos-finsent-base", "bos-finsent-ft"):
    r, ms = ask(model, "Look up the latest news on Acme Corp.", tools=[tool], systemInstruction={"parts": [{"text": "Use tools when helpful."}]},
                generationConfig={"temperature": 0, "maxOutputTokens": 64})
    part = r.json()["candidates"][0]["content"]["parts"][0]
    print(f"  tools {model:17} -> " + (f"call {part['functionCall']['name']}({part['functionCall']['args']})" if "functionCall" in part else f"no call: {part.get('text','')!r}"))

r = c.post(f"{url}/v1beta/models/bos-finsent-ft:generateContent", headers={**H, "x-goog-api-key": "wrong-key"},
           json={"contents": [{"role": "user", "parts": [{"text": "x"}]}]})
print(f"\n  wrong gateway key -> {r.status_code}")
r = c.post(f"{url}/v1beta/models/bos-finsent-ft:generateContent", headers={"x-goog-api-key": key},
           json={"contents": [{"role": "user", "parts": [{"text": "x"}]}]})
print(f"  no Google identity (the public internet) -> {r.status_code}")
PY
