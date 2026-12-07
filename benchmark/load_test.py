"""Week 2 Thursday: latency (p50/p95) under a stated load, per model.

Pure standard-library HTTP load generator (urllib + a thread pool) against
the LiteLLM gateway -- no extra dependency beyond what's already in
finetuning/.venv (this script is meant to be run from that same venv, see
README). Hits real held-out sentences through the real gateway, the same way
"the Brain" would.

Usage:
  python benchmark/load_test.py --model bos-base-qwen --concurrency 4 --n-requests 40
  python benchmark/load_test.py --model bos-finetuned-finance-v1 --concurrency 4 --n-requests 40

Writes benchmark/results/load_test_<model>.json with the stated load
(concurrency, n_requests), p50/p95 latency, error rate, and average
prompt/completion token counts (used by cost_model.py).
"""

import argparse
import json
import os
import random
import statistics
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import yaml

HERE = Path(__file__).parent
ROOT = HERE.parent
RESULTS_DIR = HERE / "results"
HELDOUT_PATH = ROOT / "finetuning" / "data" / "held_out.jsonl"
CONFIG_PATH = ROOT / "finetuning" / "config.yaml"
GATEWAY_URL = "http://localhost:4000/v1/chat/completions"


def load_env(root: Path) -> dict:
    env = {}
    env_path = root / ".env"
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k] = v
    return env


def load_prompts(n: int, seed: int, prompt_template: str) -> list[str]:
    rows = [json.loads(line) for line in HELDOUT_PATH.open() if line.strip()]
    rng = random.Random(seed)
    rng.shuffle(rows)
    chosen = (rows * (n // len(rows) + 1))[:n]  # repeat if n > held-out size
    return [prompt_template.format(sentence=r["sentence"]) for r in chosen]


def send_one(model: str, prompt: str, api_key: str) -> dict:
    body = json.dumps(
        {"model": model, "messages": [{"role": "user", "content": prompt}], "max_tokens": 8, "temperature": 0}
    ).encode()
    req = Request(
        GATEWAY_URL,
        data=body,
        method="POST",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    try:
        with urlopen(req, timeout=60) as resp:
            payload = json.loads(resp.read())
        latency = time.perf_counter() - t0
        usage = payload.get("usage", {})
        return {
            "ok": True,
            "latency_s": latency,
            "prompt_tokens": usage.get("prompt_tokens", 0),
            "completion_tokens": usage.get("completion_tokens", 0),
        }
    except (HTTPError, URLError, TimeoutError) as e:
        latency = time.perf_counter() - t0
        return {"ok": False, "latency_s": latency, "error": str(e)}


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return float("nan")
    values = sorted(values)
    idx = min(len(values) - 1, int(round(pct / 100 * (len(values) - 1))))
    return values[idx]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, choices=["bos-base-qwen", "bos-finetuned-finance-v1"])
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--n-requests", type=int, default=40)
    ap.add_argument("--seed", type=int, default=13)
    args = ap.parse_args()

    env = load_env(ROOT)
    api_key = env.get("LITELLM_MASTER_KEY")
    if not api_key:
        raise SystemExit("LITELLM_MASTER_KEY not found in .env -- copy .env.example to .env first")

    cfg = yaml.safe_load(CONFIG_PATH.read_text())
    prompts = load_prompts(args.n_requests, args.seed, cfg["prompt_template"])

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Load test: model={args.model} concurrency={args.concurrency} n_requests={args.n_requests}")
    t_start = time.perf_counter()
    results = []
    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futures = [pool.submit(send_one, args.model, p, api_key) for p in prompts]
        for fut in as_completed(futures):
            results.append(fut.result())
    wall_time = time.perf_counter() - t_start

    oks = [r for r in results if r["ok"]]
    errors = [r for r in results if not r["ok"]]
    latencies = [r["latency_s"] for r in oks]

    summary = {
        "model": args.model,
        "stated_load": {"concurrency": args.concurrency, "n_requests": args.n_requests},
        "wall_time_s": wall_time,
        "throughput_req_per_s": len(oks) / wall_time if wall_time > 0 else 0,
        "n_ok": len(oks),
        "n_errors": len(errors),
        "error_rate": len(errors) / len(results) if results else 0,
        "latency_p50_s": percentile(latencies, 50),
        "latency_p95_s": percentile(latencies, 95),
        "latency_mean_s": statistics.mean(latencies) if latencies else float("nan"),
        "avg_prompt_tokens": statistics.mean([r["prompt_tokens"] for r in oks]) if oks else 0,
        "avg_completion_tokens": statistics.mean([r["completion_tokens"] for r in oks]) if oks else 0,
        "sample_errors": [e.get("error") for e in errors[:3]],
    }

    out_path = RESULTS_DIR / f"load_test_{args.model}.json"
    out_path.write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))
    print(f"\nWrote {out_path}")


if __name__ == "__main__":
    main()
