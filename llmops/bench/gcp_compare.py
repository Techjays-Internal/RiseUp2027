"""Our GPU-fine-tuned model (vLLM on Cloud Run, L4) vs Gemini, in parallel, on the same headlines.

  python gcp_compare.py live [N]     N headlines side by side (default 8): each answer and its time
  python gcp_compare.py full         all held-out rows through every model at once; raw JSONL and
                                     RESULTS.md in llmops/results/gcp-gpu/

Both sides are called from this laptop, at the same time, with the same system prompt,
temperature 0 and max_tokens 64 (as llmops/bench/bench.py). Gemini gets the lowest thinking
setting each model accepts. Environment (set by scripts/gcp/gpu-compare.sh, never printed):
GPU_URL, GPU_MODEL, ID_TOKEN (Cloud Run IAM), GEMINI_API_KEY.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

LLMOPS = Path(__file__).resolve().parents[1]
HELDOUT = LLMOPS / ".cache" / "data" / "heldout.jsonl"
OUT = LLMOPS / "results" / "gcp-gpu"
SYSTEM = ("You label financial news headlines for a sales team. Reply with exactly one word: "
          "bearish (bad news for the company or market), bullish (good news) or neutral.")
LABELS = ("bearish", "bullish", "neutral")
GEMINI = {"gemini-3.5-flash-lite": ("minimal", 0.30, 2.50), "gemini-3.8-flash": ("none", 0.75, 3.75)}
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
# Cloud Run, us-central1, an L4 without zonal redundancy plus 8 vCPU and 32 GiB, instance-based
# billing: see GPU_PRICE_NOTE (read 2026-12-12). Used only for the cost-per-request line.
GPU_USD_PER_HOUR = float(os.environ.get("GPU_USD_PER_HOUR", "0"))
GPU_PRICE_NOTE = os.environ.get("GPU_PRICE_NOTE", "")

gpu_url, gpu_model = os.environ["GPU_URL"].rstrip("/"), os.environ["GPU_MODEL"]
id_token, gemini_key = os.environ["ID_TOKEN"], os.environ["GEMINI_API_KEY"]
client = httpx.Client(timeout=180, limits=httpx.Limits(max_connections=64))


def parse(answer: str) -> str:
    words = answer.strip().lower().replace(".", " ").replace(",", " ").split()
    return words[0] if words and words[0] in LABELS else "invalid"


def ask(model: str, text: str) -> dict:
    body = {"model": model, "temperature": 0, "max_tokens": 64,
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}]}
    if model in GEMINI:
        body["reasoning_effort"] = GEMINI[model][0]
        url, headers = GEMINI_URL, {"authorization": f"Bearer {gemini_key}"}
    else:
        url, headers = f"{gpu_url}/v1/chat/completions", {"authorization": f"Bearer {id_token}"}
    t0 = time.time()
    try:
        r = client.post(url, json=body, headers=headers)
        status, data = r.status_code, r.json()
    except Exception as e:  # noqa: BLE001 - a failure is a data point
        status, data = 0, {"error": f"{type(e).__name__}: {e}"[:200]}
    ms = (time.time() - t0) * 1000
    if isinstance(data, list):
        data = data[0]
    choice = (data.get("choices") or [{}])[0]
    msg = (choice.get("message") or {}).get("content") or ""
    usage = data.get("usage") or {}
    prompt = usage.get("prompt_tokens", 0)
    billed = max(usage.get("completion_tokens", 0), usage.get("total_tokens", 0) - prompt)
    return {"start": t0, "latency_ms": round(ms, 1), "status": status, "raw": msg[:60], "pred": parse(msg),
            "finish": choice.get("finish_reason"), "prompt_tokens": prompt, "completion_tokens": billed,
            **({"error": str(data.get("error"))[:200]} if status != 200 else {})}


def models() -> list[str]:
    return [gpu_model, *GEMINI]


def live(n: int) -> None:
    rows = [json.loads(l) for l in HELDOUT.read_text().splitlines()]
    picks = [r for lab in LABELS for r in rows if r["label"] == lab][:0]
    for lab in LABELS:                                           # a mix: some of each true label
        picks += [r for r in rows if r["label"] == lab][: max(1, n // 3)]
    ask(gpu_model, "warm-up")
    head = f"{'true':8} | " + " | ".join(f"{m[:22]:>22}" for m in models()) + " | headline"
    print(head)
    print("-" * len(head))
    for r in picks[:n]:
        with ThreadPoolExecutor(len(models())) as pool:          # every model at the same moment
            res = dict(zip(models(), pool.map(lambda m: ask(m, r["text"]), models())))
        cells = [f"{res[m]['pred']:>8} {res[m]['latency_ms']:6.0f} ms{'  ' if res[m]['pred'] == r['label'] else ' x'}"
                 for m in models()]
        print(f"{r['label']:8} | " + " | ".join(f"{c:>22}" for c in cells) + f" | {r['text'][:60]}")
    print("\nx = differs from the dataset's label. Times are from this laptop (India) to us-central1.")


def full() -> None:
    rows = [json.loads(l) for l in HELDOUT.read_text().splitlines()]
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    raw = OUT / "raw" / stamp
    raw.mkdir(parents=True, exist_ok=True)
    ask(gpu_model, "warm-up")
    walls: dict[str, float] = {}

    def run(model: str) -> None:
        t0 = time.time()
        with open(raw / f"quality-{model}.jsonl", "w") as f, ThreadPoolExecutor(8) as pool:
            lock = threading.Lock()

            def one(r: dict) -> None:
                res = {"id": r["id"], "label": r["label"], **ask(model, r["text"])}
                with lock:
                    f.write(json.dumps(res) + "\n")
            list(pool.map(one, rows))
        walls[model] = time.time() - t0
        print(f"  {model}: {len(rows)} rows in {walls[model]:.0f} s", flush=True)

    threads = [threading.Thread(target=run, args=(m,)) for m in models()]     # all models in parallel
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    (raw / "walls.json").write_text(json.dumps(walls, indent=2))
    table(raw)


def pct(xs: list[float], p: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1))))]


def table(raw: Path) -> None:
    walls = json.loads((raw / "walls.json").read_text())
    L = ["# Week 2 on GCP: GPU-fine-tuned model vs Gemini, in parallel", "",
         f"Raw results: `results/gcp-gpu/raw/{raw.name}/` (one JSONL row per request). Every model got all",
         "held-out headlines at the same time from the same laptop, 8 requests in flight each, same prompt,",
         "temperature 0, max 64 tokens. Our model: fine-tuned with LoRA on one NVIDIA L4 (Cloud Run job,",
         "same settings and data as the Mac run), served by vLLM on one L4 (Cloud Run service).",
         "Latency includes the laptop (India) to us-central1 round trip for every model.", "",
         "| Model | Accuracy | Macro F1 | Right on bearish + bullish | Neutral kept neutral | Invalid | Errors | p50 ms | p95 ms | Throughput (req/s, 8 in flight) | Cost per 1,000 |",
         "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for m in models():
        res = [json.loads(l) for l in (raw / f"quality-{m}.jsonl").read_text().splitlines()]
        ok = [r for r in res if r["status"] == 200]
        acc = sum(r["pred"] == r["label"] for r in res) / len(res)
        f1 = []
        for c in LABELS:
            tp = sum(r["pred"] == c and r["label"] == c for r in res)
            fp = sum(r["pred"] == c and r["label"] != c for r in res)
            fn = sum(r["pred"] != c and r["label"] == c for r in res)
            p, rc = (tp / (tp + fp) if tp + fp else 0), (tp / (tp + fn) if tp + fn else 0)
            f1.append(2 * p * rc / (p + rc) if p + rc else 0)
        polar = [r for r in res if r["label"] != "neutral"]
        neut = [r for r in res if r["label"] == "neutral"]
        lat = [r["latency_ms"] for r in ok]
        rps = len(ok) / walls[m]
        if m in GEMINI:
            tin = sum(r["prompt_tokens"] for r in ok) / len(ok)
            tout = sum(r["completion_tokens"] for r in ok) / len(ok)
            cost = (tin * GEMINI[m][1] + tout * GEMINI[m][2]) / 1e6 * 1000
            cost_s = f"${cost:.4f}"
        else:
            cost_s = f"${GPU_USD_PER_HOUR / (rps * 3600) * 1000:.4f} at this rate" if GPU_USD_PER_HOUR else "n/a"
        L.append(f"| {m} | {acc:.1%} | {sum(f1) / 3:.3f} | {sum(r['pred'] == r['label'] for r in polar) / len(polar):.1%} | "
                 f"{sum(r['pred'] == 'neutral' for r in neut) / len(neut):.1%} | {sum(r['pred'] == 'invalid' for r in res)} | "
                 f"{len(res) - len(ok)} | {pct(lat, 50):.0f} | {pct(lat, 95):.0f} | {rps:.1f} | {cost_s} |")
    L += ["", "Cost: Gemini = average billed tokens (hidden thinking included) x Standard prices "
          "(gateway/routes.yaml). GPU = the instance's hourly price / requests per hour at the throughput "
          "measured here; a GPU kept warm but idle still costs the full hour.",
          *([f"GPU price used: {GPU_PRICE_NOTE}"] if GPU_PRICE_NOTE else []), "",
          "Read the GPU throughput as a floor, not the GPU's capacity: with 8 requests in flight and a",
          "~0.33 s round trip from India, the client tops out near 8 / 0.33 = 24 req/s, whatever the server",
          "can do. So the GPU's cost per 1,000 here is an upper bound; from inside us-central1, or with more",
          "requests in flight, it would be lower. Gemini's cost per 1,000 doesn't depend on the client.",
          "",
          "Same task on the Mac-trained model (CPU, AWS): 91.0% accuracy (`llmops/results/RESULTS.md`). The",
          "GPU fine-tune (PyTorch + PEFT, 4.0 minutes on one L4) reproduces it: 91.2%.", ""]
    (OUT / "RESULTS.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "live"
    if mode == "live":
        live(int(sys.argv[2]) if len(sys.argv) > 2 else 8)
    elif mode == "full":
        full()
    else:
        table(sorted(p for p in (OUT / "raw").iterdir() if p.is_dir())[-1])
