"""Monday check: do the model settings in .env actually work?

Uses only the Python standard library so it runs before any `pip install`.
Run from the repo root:  python3 scripts/check_env.py
"""
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
REQUIRED = ["OPENAI_BASE_URL", "OPENAI_API_KEY", "MODEL_NAME"]


def load_env(path):
    """Tiny .env reader: KEY=value lines, '#' comments ignored."""
    values = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def call(url, key, body=None):
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode() if body else None,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=150) as resp:
        return json.loads(resp.read())


def main():
    if not ENV_PATH.exists():
        sys.exit("FAIL: no .env file. Run: cp .env.example .env  and fill it in.")
    env = load_env(ENV_PATH)
    missing = [k for k in REQUIRED if not env.get(k)]
    if missing:
        sys.exit(f"FAIL: .env is missing: {', '.join(missing)}")

    base, key, model = env["OPENAI_BASE_URL"].rstrip("/"), env["OPENAI_API_KEY"], env["MODEL_NAME"]
    print(f"Endpoint: {base}\nModel:    {model}")

    try:
        models = call(f"{base}/models", key)
        names = [m.get("id") for m in models.get("data", [])]
        print(f"OK   /models lists {len(names)} model(s): {', '.join(names[:10])}")
        if names and model not in names:
            print(f"WARN MODEL_NAME '{model}' is not in that list")
    except (urllib.error.URLError, OSError, ValueError) as e:
        print(f"WARN /models failed ({e}); trying a chat call anyway")

    start = time.perf_counter()
    try:
        reply = call(f"{base}/chat/completions", key, {
            "model": model,
            "messages": [{"role": "user", "content": "Reply with exactly: pong"}],
        })
    except urllib.error.HTTPError as e:
        sys.exit(f"FAIL chat call: HTTP {e.code} {e.read().decode()[:300]}")
    except (urllib.error.URLError, OSError) as e:
        sys.exit(f"FAIL chat call: cannot reach {base} ({e}). Is the subAPI running?")
    ms = (time.perf_counter() - start) * 1000

    text = reply["choices"][0]["message"]["content"]
    usage = reply.get("usage", {})
    print(f"OK   chat reply: {text!r}  ({ms:.0f} ms, tokens: {usage})")
    print("PASS: .env settings work.")


if __name__ == "__main__":
    main()
