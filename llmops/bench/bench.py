"""Quality and latency benchmark, through the gateway. Standard library only, so it runs on
the serving host as well as a laptop.

  python3 bench.py quality --models m1,m2 --heldout heldout.jsonl --out raw/ [--limit N]
      every held-out headline, every model, temperature 0; one JSONL row per request
  python3 bench.py load --models m1,m2 --heldout heldout.jsonl --out raw/ --concurrency 1,4,8 --requests 200
      closed-loop load: C workers each send their next request as soon as the last returns,
      for N requests per level; one JSONL row per request (start, end, status, tokens)

GATEWAY_URL (default http://127.0.0.1:8088) and GATEWAY_KEY come from the environment.
Every model gets the same system prompt, the same headline, temperature 0 and max_tokens 64
(16 was too few: Gemini 3.8 Flash sometimes thinks even when told not to, and the hidden
thinking counts against the limit, leaving an empty answer; DECISIONS.md D27).
Gemini models get the lowest thinking setting each accepts ("none" for 3.8 Flash, "minimal" for
3.5 Flash-Lite, which refuses "none"): a one-word label needs no thinking, and thinking tokens
are billed (DECISIONS.md D27).
"""
from __future__ import annotations

import argparse
import json
import os
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SYSTEM = ("You label financial news headlines for a sales team. Reply with exactly one word: "
          "bearish (bad news for the company or market), bullish (good news) or neutral.")
LABELS = ("bearish", "bullish", "neutral")
LOWEST_THINKING = {"gemini-3.8-flash": "none", "gemini-3.5-flash-lite": "minimal"}
URL = os.environ.get("GATEWAY_URL", "http://127.0.0.1:8088")
KEY = os.environ.get("GATEWAY_KEY", "")


def ask(model: str, text: str) -> dict:
    body = {"model": model, "temperature": 0, "max_tokens": 64,
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}]}
    if model.startswith("gemini"):
        body["reasoning_effort"] = LOWEST_THINKING.get(model, "low")
    req = urllib.request.Request(f"{URL}/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"content-type": "application/json", "authorization": f"Bearer {KEY}"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            data, status = json.loads(r.read()), r.status
    except urllib.error.HTTPError as e:
        data, status = {"error": e.read().decode(errors="replace")[:300]}, e.code
    except Exception as e:  # noqa: BLE001 - every failure is a data point
        data, status = {"error": f"{type(e).__name__}: {e}"[:300]}, 0
    t1 = time.time()
    choice = (data.get("choices") or [{}])[0]
    msg = (choice.get("message") or {}).get("content") or ""
    usage = data.get("usage") or {}
    prompt, shown = usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)
    billed = max(shown, usage.get("total_tokens", 0) - prompt)   # hidden thinking is billed as output
    return {"start": round(t0, 4), "end": round(t1, 4), "latency_ms": round((t1 - t0) * 1000, 1),
            "status": status, "raw": msg[:80], "pred": parse(msg), "finish": choice.get("finish_reason"),
            "prompt_tokens": prompt, "completion_tokens": billed, "visible_completion_tokens": shown,
            **({"error": data["error"]} if "error" in data else {})}


def parse(answer: str) -> str:
    words = answer.strip().lower().replace(".", " ").replace(",", " ").split()
    return words[0] if words and words[0] in LABELS else "invalid"


def load_heldout(path: str, limit: int | None) -> list[dict]:
    rows = [json.loads(l) for l in open(path)]
    return rows[:limit] if limit else rows


def quality(args) -> None:
    rows = load_heldout(args.heldout, args.limit)
    for model in args.models.split(","):
        out = Path(args.out) / f"quality-{model}.jsonl"
        lock, done = threading.Lock(), [0]
        with open(out, "w") as f, ThreadPoolExecutor(args.workers) as pool:
            def one(row: dict) -> None:
                r = {"id": row["id"], "label": row["label"], **ask(model, row["text"])}
                with lock:
                    f.write(json.dumps(r) + "\n")
                    done[0] += 1
            list(pool.map(one, rows))
        res = [json.loads(l) for l in open(out)]
        acc = sum(r["pred"] == r["label"] for r in res) / len(res)
        print(f"quality {model}: {len(res)} rows, accuracy {acc:.3f}, errors {sum(r['status'] != 200 for r in res)}", flush=True)


def load(args) -> None:
    texts = [r["text"] for r in load_heldout(args.heldout, None)]
    for model in args.models.split(","):
        for c in (int(x) for x in args.concurrency.split(",")):
            out = Path(args.out) / f"load-{model}-c{c}.jsonl"
            nxt, lock = [0], threading.Lock()
            ask(model, texts[-1])                                    # warm-up, not recorded
            t0 = time.time()
            with open(out, "w") as f:
                def worker() -> None:
                    while True:
                        with lock:
                            i = nxt[0]
                            if i >= args.requests:
                                return
                            nxt[0] += 1
                        r = {"i": i, "concurrency": c, **ask(model, texts[i % len(texts)])}
                        with lock:
                            f.write(json.dumps(r) + "\n")
                threads = [threading.Thread(target=worker) for _ in range(c)]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join()
            wall = time.time() - t0
            lat = sorted(json.loads(l)["latency_ms"] for l in open(out))
            print(f"load {model} c={c}: {args.requests} req in {wall:.1f}s = {args.requests / wall:.2f} req/s, "
                  f"p50 {lat[len(lat) // 2]:.0f} ms, p95 {lat[int(len(lat) * 0.95)]:.0f} ms", flush=True)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["quality", "load"])
    p.add_argument("--models", required=True)
    p.add_argument("--heldout", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--limit", type=int)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--concurrency", default="1,4,8")
    p.add_argument("--requests", type=int, default=200)
    args = p.parse_args()
    Path(args.out).mkdir(parents=True, exist_ok=True)
    (quality if args.mode == "quality" else load)(args)


if __name__ == "__main__":
    main()
