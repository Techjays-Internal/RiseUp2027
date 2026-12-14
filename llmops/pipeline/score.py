"""Score any model on a test split with the same prompt and metrics.

Backends:
  openai   any OpenAI-compatible endpoint: llama.cpp server, mlx_lm.server, the LiteLLM gateway
  bedrock  Amazon Bedrock Converse API (hosted models; credentials from the AWS profile/role)
  gemini   Google Gemini API (key from the variable named by --api-key-env; thinking level via --thinking-level)

Prompt styles: 0 examples (zero-shot) or 5 labelled examples from the training split (few-shot).
Records per-item answers, latency and token usage, so cost per request can be computed later
with prices.json (prices are entered from the AWS pricing page on the day; never guessed here).

Examples:
  python score.py --backend bedrock --model amazon.nova-micro-v1:0 --name nova-micro --split test --limit 1
  python score.py --backend openai --base-url http://127.0.0.1:8080/v1 --model local --name qwen-ft --split test
  GEMINI_API_KEY="$(gcloud secrets versions access latest --secret=gemini-api-key --project=<project>)" \
    python score.py --backend gemini --model gemini-3.8-flash --name gemini-3.8-flash --api-key-env GEMINI_API_KEY \
    --thinking-level low --max-tokens 2048 --split test
  python score.py --recompute ../results/nova-pro-*.json   # rebuild metrics (incl. confusion) from stored items

Every result file carries the same metric block (accuracy + Wilson CI, macro F1, per-class scores, invalid
answers and the confusion matrix), computed by common.metrics() from the per-item answers it stores.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import DATA, RESULTS, SYSTEM, metrics, parse_label, percentile, read_jsonl, rel, text_and_label
from versions import versions

FEW_SHOT_SEED = 11
FEW_SHOT_MIX = ("neutral", "bullish", "bearish", "neutral", "bullish")   # roughly the class mix of the data


def few_shot_examples(k: int) -> list[tuple[str, str]]:
    if k == 0:
        return []
    pool = [text_and_label(r) for r in read_jsonl(DATA / "train.jsonl")]
    random.Random(FEW_SHOT_SEED).shuffle(pool)
    picked, used = [], set()
    for want in FEW_SHOT_MIX[:k]:
        for i, (t, l) in enumerate(pool):
            if l == want and i not in used:
                picked.append((t, l))
                used.add(i)
                break
    return picked


def build_messages(text: str, shots: list[tuple[str, str]]) -> list[dict]:
    msgs = []
    for t, l in shots:
        msgs += [{"role": "user", "content": t}, {"role": "assistant", "content": l}]
    return msgs + [{"role": "user", "content": text}]


# ---------------------------------------------------------------- backends

class Bedrock:
    def __init__(self, model: str, max_tokens: int, region: str):
        import boto3
        from botocore.config import Config
        self.model, self.max_tokens = model, max_tokens
        self.client = boto3.client("bedrock-runtime", region_name=region,
                                   config=Config(retries={"max_attempts": 8, "mode": "adaptive"}))

    def __call__(self, messages: list[dict]) -> dict:
        t0 = time.perf_counter()
        r = self.client.converse(
            modelId=self.model,
            system=[{"text": SYSTEM}],
            messages=[{"role": m["role"], "content": [{"text": m["content"]}]} for m in messages],
            inferenceConfig={"temperature": 0, "maxTokens": self.max_tokens},
        )
        ms = (time.perf_counter() - t0) * 1000
        text = "".join(c.get("text", "") for c in r["output"]["message"]["content"])
        u = r.get("usage", {})
        return {"answer": text, "latency_ms": round(ms, 1), "server_latency_ms": r.get("metrics", {}).get("latencyMs"),
                "input_tokens": u.get("inputTokens", 0), "output_tokens": u.get("outputTokens", 0)}


class Gemini:
    """Google Gemini API (generateContent, REST). The key goes in a header, never in the URL, so it cannot
    leak into logs or error text. Thinking tokens are billed as output, so they are counted in output_tokens
    (and also kept separately as thinking_tokens)."""
    URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    def __init__(self, model: str, max_tokens: int, api_key: str, thinking_level: str = ""):
        if not api_key:
            raise SystemExit("gemini backend: the API key environment variable is empty (see --api-key-env)")
        self.url, self.max_tokens, self.key, self.thinking_level = self.URL.format(model=model), max_tokens, api_key, thinking_level

    def body(self, messages: list[dict]) -> dict:
        gen = {"temperature": 0, "maxOutputTokens": self.max_tokens}
        if self.thinking_level:
            gen["thinkingConfig"] = {"thinkingLevel": self.thinking_level}
        return {"systemInstruction": {"parts": [{"text": SYSTEM}]},
                "contents": [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
                             for m in messages],
                "generationConfig": gen}

    @staticmethod
    def parse(r: dict) -> dict:
        parts = ((r.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
        u = r.get("usageMetadata") or {}
        thinking = u.get("thoughtsTokenCount", 0)
        return {"answer": "".join(p.get("text", "") for p in parts if not p.get("thought")),
                "input_tokens": u.get("promptTokenCount", 0),
                "output_tokens": u.get("candidatesTokenCount", 0) + thinking, "thinking_tokens": thinking,
                "finish_reason": (r.get("candidates") or [{}])[0].get("finishReason")}

    def __call__(self, messages: list[dict]) -> dict:
        req = urllib.request.Request(self.url, data=json.dumps(self.body(messages)).encode(),
                                     headers={"Content-Type": "application/json", "x-goog-api-key": self.key})
        last = None
        for attempt in range(6):
            try:
                t0 = time.perf_counter()
                with urllib.request.urlopen(req, timeout=120) as resp:
                    r = json.loads(resp.read())
                return {**self.parse(r), "latency_ms": round((time.perf_counter() - t0) * 1000, 1)}
            except urllib.error.HTTPError as e:
                if e.code not in (429, 500, 502, 503, 504):   # a bad request will not succeed on retry
                    raise RuntimeError(f"HTTP {e.code}: {e.read()[:300].decode(errors='replace')}") from None
                last = f"HTTP {e.code}"
                time.sleep(min(2 ** attempt, 30))
            except Exception as e:  # noqa: BLE001 - retried (timeouts, connection), then reported per item
                last = str(e).replace(self.key, "***")
                time.sleep(min(2 ** attempt, 30))
        raise RuntimeError(f"request failed after retries: {last}")


class OpenAICompatible:
    def __init__(self, base_url: str, model: str, max_tokens: int, api_key: str | None, extra: dict):
        self.url, self.model, self.max_tokens = base_url.rstrip("/") + "/chat/completions", model, max_tokens
        self.headers = {"Content-Type": "application/json"}
        if api_key:
            self.headers["Authorization"] = f"Bearer {api_key}"
        self.extra = extra

    def __call__(self, messages: list[dict]) -> dict:
        body = {"model": self.model, "temperature": 0, "max_tokens": self.max_tokens,
                "messages": [{"role": "system", "content": SYSTEM}, *messages], **self.extra}
        req = urllib.request.Request(self.url, data=json.dumps(body).encode(), headers=self.headers)
        last = None
        for attempt in range(5):
            try:
                t0 = time.perf_counter()
                with urllib.request.urlopen(req, timeout=120) as resp:
                    r = json.loads(resp.read())
                ms = (time.perf_counter() - t0) * 1000
                u = r.get("usage") or {}
                return {"answer": r["choices"][0]["message"].get("content") or "", "latency_ms": round(ms, 1),
                        "input_tokens": u.get("prompt_tokens", 0), "output_tokens": u.get("completion_tokens", 0)}
            except Exception as e:  # noqa: BLE001 - retried, then reported per item
                last = e
                time.sleep(2 ** attempt)
        raise RuntimeError(f"request failed after retries: {last}")


# ---------------------------------------------------------------- main

def recompute(path: Path) -> dict:
    """Recompute the metric block of an existing result file from its per-item gold/pred (no model calls)."""
    d = json.loads(path.read_text())
    d.update(metrics([i["gold"] for i in d["items"]], [i["pred"] for i in d["items"]]))
    items = d.pop("items")
    d["items"] = items                     # keep the per-item list last, as score.py writes it
    path.write_text(json.dumps(d, indent=2))
    return d


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "--recompute":
        for f in sys.argv[2:]:
            d = recompute(Path(f))
            print(rel(f), {k: d[k] for k in ("n", "accuracy", "macro_f1", "invalid_answers")})
        return
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", choices=("bedrock", "openai", "gemini"), required=True)
    ap.add_argument("--model", required=True, help="Bedrock model/inference-profile ID, or the endpoint's model name")
    ap.add_argument("--name", required=True, help="result name, e.g. nova-micro or qwen2.5-1.5b-ft-q4")
    ap.add_argument("--split", default="test", choices=("test", "fiqa", "valid"))
    ap.add_argument("--shots", type=int, default=0, choices=(0, 5))
    ap.add_argument("--limit", type=int, default=0, help="score only the first N items (0 = all)")
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--rpm", type=float, default=0, help="pace requests to this many per minute (account quota), 0 = no pacing")
    ap.add_argument("--max-tokens", type=int, default=5)
    ap.add_argument("--region", default=os.environ.get("AWS_REGION", "us-east-1"))
    ap.add_argument("--base-url", default="http://127.0.0.1:8080/v1")
    ap.add_argument("--api-key-env", default="", help="environment variable holding the endpoint's API key")
    ap.add_argument("--thinking-level", default="", help="gemini: thinkingLevel (gemini-3.8-flash: low; it rejects minimal); empty = model default")
    ap.add_argument("--extra-body", default="{}", help='JSON merged into the request, e.g. {"chat_template_kwargs":{"enable_thinking":false}}')
    ap.add_argument("--out", default="", help="output file (default results/<name>-<split>-<shots>shot.json)")
    a = ap.parse_args()

    rows = [text_and_label(r) for r in read_jsonl(DATA / f"{a.split}.jsonl")]
    if a.limit:
        rows = rows[: a.limit]
    shots = few_shot_examples(a.shots)
    key = os.environ.get(a.api_key_env) if a.api_key_env else None
    if a.backend == "bedrock":
        call = Bedrock(a.model, a.max_tokens, a.region)
    elif a.backend == "gemini":
        call = Gemini(a.model, a.max_tokens, key or "", a.thinking_level)
    else:
        call = OpenAICompatible(a.base_url, a.model, a.max_tokens, key, json.loads(a.extra_body))

    pace_lock, next_at = threading.Lock(), [time.monotonic()]

    def pace():
        if not a.rpm:
            return
        with pace_lock:
            wait = next_at[0] - time.monotonic()
            next_at[0] = max(next_at[0], time.monotonic()) + 60.0 / a.rpm
        if wait > 0:
            time.sleep(wait)

    def one(item):
        text, gold = item
        pace()
        try:
            r = call(build_messages(text, shots))
        except Exception as e:  # noqa: BLE001
            r = {"answer": "", "error": str(e)[:300], "latency_ms": None, "input_tokens": 0, "output_tokens": 0}
        return {"gold": gold, "pred": parse_label(r["answer"]), **r}

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=a.concurrency) as ex:
        items = list(ex.map(one, rows))
    wall = time.perf_counter() - t0

    lat = [i["latency_ms"] for i in items if i["latency_ms"] is not None]
    out = {
        "name": a.name, "backend": a.backend, "model": a.model, "split": a.split, "shots": a.shots,
        "max_tokens": a.max_tokens, "concurrency": a.concurrency, "rpm": a.rpm,
        **({"thinking_level": a.thinking_level or "model default"} if a.backend == "gemini" else {}),
        **metrics([i["gold"] for i in items], [i["pred"] for i in items]),
        "errors": sum(1 for i in items if i.get("error")),
        "latency_ms": {"p50": round(percentile(lat, 50), 1), "p95": round(percentile(lat, 95), 1),
                       "p99": round(percentile(lat, 99), 1), "first": items[0]["latency_ms"] if items else None},
        "wall_seconds": round(wall, 1),
        "tokens": {"input": sum(i["input_tokens"] for i in items), "output": sum(i["output_tokens"] for i in items),
                   **({"thinking": sum(i.get("thinking_tokens", 0) for i in items)} if a.backend == "gemini" else {})},
        "versions": versions(),
        "items": items,
    }
    path = Path(a.out) if a.out else RESULTS / f"{a.name}-{a.split}-{a.shots}shot.json"
    path.write_text(json.dumps(out, indent=2))
    print("wrote", rel(path))
    print(json.dumps({k: out[k] for k in ("name", "n", "accuracy", "macro_f1", "invalid_answers", "errors",
                                          "latency_ms", "tokens")}))
    if out["errors"]:
        print("first error:", next(i["error"] for i in items if i.get("error")))


if __name__ == "__main__":
    main()
