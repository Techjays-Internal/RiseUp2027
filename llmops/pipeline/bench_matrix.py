"""Equal-concurrency load test of every model the gateway serves, with one comparison table.

Every route in the gateway's LiteLLM config (stacks/llm-gateway-demo/gateway/litellm-config.yaml) except
the aliases that only fall back to another route (`finance`, `hosted`) is driven at the SAME concurrency
levels with the SAME prompts: the 50 items of golden_set.jsonl (committed, sha256 pinned in release.json),
sent in the same order, the same number of requests per level. As in bench.py, a failed request is not
retried: an HTTP 429 from the gateway's rate limits or a Bedrock quota counts as an error, so the error
rate shows where a route stops scaling.

Per route and level: p50/p95 latency, requests per second, error rate (with HTTP status counts), answers
correct (golden labels), mean tokens, and cost per 1,000 requests:
  hosted (Bedrock)   mean measured tokens x list price (prices.json)
  finance-local      self-hosted USD per hour (cost.json: model only and full stack) / requests per hour
                     at THAT level's measured throughput (so it falls as the load rises)

  python bench_matrix.py --base-url http://<alb>/v1 --api-key-env LITELLM_MASTER_KEY \
      --levels 1,4,8 --requests 120 --label aws-matrix

Writes results/bench-matrix-<label>.json and results/bench-matrix-<label>.md.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import REPO, RESULTS, SYSTEM, parse_label, percentile, read_jsonl
from versions import versions

HERE = Path(__file__).resolve().parent
GATEWAY_CONFIG = REPO / "stacks" / "llm-gateway-demo" / "gateway" / "litellm-config.yaml"
GOLDEN = HERE / "golden_set.jsonl"
SELF_HOSTED = "finance-local"
MAX_TOKENS = 5  # same as bench.py and scoring: a one-word label


def gateway_routes(config_text: str) -> list[str]:
    """Model names of the gateway config, minus the aliases listed under router_settings.fallbacks."""
    names = re.findall(r"^\s*-\s*model_name:\s*([\w.-]+)", config_text, flags=re.M)
    fallbacks = config_text.split("fallbacks:", 1)[1] if "fallbacks:" in config_text else ""
    block = fallbacks.split("\n\n", 1)[0]
    aliases = set(re.findall(r"^\s*-\s*([\w.-]+):\s*\[", block, flags=re.M))
    return [n for n in names if n not in aliases]


def load_prompts(path: Path = GOLDEN) -> list[tuple[str, str]]:
    return [(r["text"], r["label"]) for r in read_jsonl(path)]


class Client:
    """One OpenAI-compatible chat call per request, no retries; returns status, latency and tokens."""

    def __init__(self, base_url: str, model: str, api_key: str | None, timeout: float = 120):
        self.url, self.model, self.timeout = base_url.rstrip("/") + "/chat/completions", model, timeout
        self.headers = {"Content-Type": "application/json"}
        if api_key:
            self.headers["Authorization"] = f"Bearer {api_key}"

    def __call__(self, text: str) -> dict:
        body = {"model": self.model, "temperature": 0, "max_tokens": MAX_TOKENS,
                "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}]}
        req = urllib.request.Request(self.url, data=json.dumps(body).encode(), headers=self.headers)
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                r = json.loads(resp.read())
            u = r.get("usage") or {}
            return {"status": 200, "latency_ms": (time.perf_counter() - t0) * 1000,
                    "answer": r["choices"][0]["message"].get("content") or "",
                    "input_tokens": u.get("prompt_tokens", 0), "output_tokens": u.get("completion_tokens", 0)}
        except urllib.error.HTTPError as e:
            return {"status": e.code, "latency_ms": (time.perf_counter() - t0) * 1000}
        except Exception as e:  # noqa: BLE001 - timeouts and connection errors count as errors
            return {"status": f"error:{type(e).__name__}", "latency_ms": (time.perf_counter() - t0) * 1000}


def run_level(call, prompts: list[tuple[str, str]], concurrency: int, requests: int) -> dict:
    items = [prompts[i % len(prompts)] for i in range(requests)]
    started, t0 = time.time(), time.perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency) as ex:
        results = list(ex.map(lambda it: (call(it[0]), it[1]), items))
    wall = time.perf_counter() - t0
    ended = time.time()
    # perf_counter stops while macOS sleeps, the wall clock does not (14 Dec final run: the Mac slept
    # ~12 min mid-level, perf time 150 s against 855 s on the clock, and 2 in-flight requests timed out).
    # Throughput stays on active time; the gap is reported so the level can be discarded or re-run.
    suspended = max(0.0, (ended - started) - wall)
    ok = [(r, gold) for r, gold in results if r["status"] == 200]
    lat = [r["latency_ms"] for r, _ in ok]
    n_ok = len(ok)
    return {
        "started_at": round(started, 1), "ended_at": round(ended, 1), "concurrency": concurrency,
        "host_suspended_seconds": round(suspended, 1), "host_suspended": suspended > 5,
        "requests": requests, "errors": requests - n_ok, "error_rate": round((requests - n_ok) / requests, 4),
        "status_counts": {str(k): v for k, v in sorted(Counter(str(r["status"]) for r, _ in results).items())},
        "rps": round(n_ok / wall, 2) if wall > 0 else 0.0, "wall_seconds": round(wall, 1),
        "p50_ms": round(percentile(lat, 50), 1) if lat else None,
        "p95_ms": round(percentile(lat, 95), 1) if lat else None,
        "max_ms": round(max(lat), 1) if lat else None,
        "correct_rate": round(sum(parse_label(r["answer"]) == gold for r, gold in ok) / n_ok, 4) if n_ok else None,
        "mean_input_tokens": round(sum(r["input_tokens"] for r, _ in ok) / n_ok, 1) if n_ok else None,
        "mean_output_tokens": round(sum(r["output_tokens"] for r, _ in ok) / n_ok, 1) if n_ok else None,
    }


def cost_per_1k(route: str, lvl: dict, prices: dict, cost: dict) -> dict:
    """USD per 1,000 requests: hosted from measured tokens x list price; self-hosted from the hourly cost
    at this level's throughput. None when the level had no successful request or no price is known."""
    if route == SELF_HOSTED:
        if not lvl["rps"]:
            return {"model_only": None, "full_stack": None}
        per_hour = lvl["rps"] * 3600
        return {"model_only": round(cost["self_hosted_model_only_usd_per_hour"] / per_hour * 1000, 5),
                "full_stack": round(cost["self_hosted_usd_per_hour"] / per_hour * 1000, 5)}
    p = prices.get(route)
    if not p or lvl["mean_input_tokens"] is None:
        return {"hosted": None}
    return {"hosted": round((lvl["mean_input_tokens"] * p["input"] + lvl["mean_output_tokens"] * p["output"]) / 1e6 * 1000, 5)}


def fmt_cost(c: dict) -> str:
    if "hosted" in c:
        return "—" if c["hosted"] is None else f"${c['hosted']:.4f}"
    if c["model_only"] is None:
        return "—"
    return f"${c['model_only']:.4f} model / ${c['full_stack']:.4f} stack"


def build_table(out: dict) -> str:
    def ms(v):
        return "—" if v is None else f"{v:.0f}"

    lines = [f"# Equal-concurrency benchmark through the gateway: `{out['label']}`", "",
             f"Generated by `llmops/pipeline/bench_matrix.py`. Every route at the same levels "
             f"({', '.join(str(c) for c in out['levels'])} in parallel), {out['requests_per_level']} requests per level, "
             f"the same {out['prompts']} prompts (`golden_set.jsonl`) in the same order, max_tokens {MAX_TOKENS}, "
             "no client retries (HTTP 429 and timeouts count as errors).", "",
             "Cost per 1,000 requests: hosted = mean measured tokens x list price (`prices.json`); "
             "finance-local = self-hosted USD per hour (`cost.json`) / requests per hour at that level's throughput.", "",
             "| Parallel | Route | Requests | Error rate (HTTP status counts) | Requests/s | p50 / p95 (ms) | Correct | $ per 1,000 requests |",
             "|---|---|---|---|---|---|---|---|"]
    for c in out["levels"]:
        for route, d in out["routes"].items():
            lvl = next((x for x in d["levels"] if x["concurrency"] == c), None)
            if lvl is None:
                continue
            status = ", ".join(f"{k}: {v}" for k, v in lvl["status_counts"].items())
            correct = "—" if lvl["correct_rate"] is None else f"{lvl['correct_rate']:.0%}"
            lines.append(f"| {c} | {route} | {lvl['requests']} | {lvl['error_rate']:.1%} ({status}) | {lvl['rps']:g} | "
                         f"{ms(lvl['p50_ms'])} / {ms(lvl['p95_ms'])} | {correct} | {fmt_cost(lvl['cost_per_1k'])} |")
    lines += ["", "First request per route (unmeasured warm-up, ms): "
              + ", ".join(f"{r} {d['first_request_ms']:.0f}" for r, d in out["routes"].items()), ""]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", required=True, help="gateway base URL ending in /v1")
    ap.add_argument("--api-key-env", default="LITELLM_MASTER_KEY", help="name of the env var holding the gateway key")
    ap.add_argument("--routes", default="", help="comma-separated routes (default: every route in the gateway config)")
    ap.add_argument("--config", default=str(GATEWAY_CONFIG))
    ap.add_argument("--levels", default="1,4,8")
    ap.add_argument("--requests", type=int, default=120, help="requests per route and level (identical for all)")
    ap.add_argument("--gap-seconds", type=float, default=0, help="idle time between levels and routes")
    ap.add_argument("--label", default="local")
    ap.add_argument("--put-metrics", action="store_true", help="publish to CloudWatch InfraPilot/LLMBench (dashboard)")
    ap.add_argument("--results", default=str(RESULTS))
    a = ap.parse_args()

    routes = [r for r in a.routes.split(",") if r] or gateway_routes(Path(a.config).read_text())
    levels = [int(x) for x in a.levels.split(",")]
    prompts = load_prompts()
    key = os.environ.get(a.api_key_env) if a.api_key_env else None
    prices = {k: v for k, v in json.loads((HERE / "prices.json").read_text()).items() if not k.startswith("_")}
    cost = json.loads((RESULTS / "cost.json").read_text())
    host = a.base_url.split("/")[2]
    host = host if host.split(":")[0] in ("localhost", "127.0.0.1") else "<alb-dns>"  # no endpoint in committed results
    out = {"label": a.label, "base_url_host": host, "levels": levels,
           "requests_per_level": a.requests, "prompts": len(prompts), "routes": {}, "versions": versions()}
    for i, route in enumerate(routes):
        call = Client(a.base_url, route, key)
        first = call(prompts[0][0])
        out["routes"][route] = {"first_request_ms": round(first["latency_ms"], 1), "first_status": first["status"], "levels": []}
        for j, c in enumerate(levels):
            if a.gap_seconds and (i or j):
                time.sleep(a.gap_seconds)
            lvl = run_level(call, prompts, c, a.requests)
            lvl["cost_per_1k"] = cost_per_1k(route, lvl, prices, cost)
            out["routes"][route]["levels"].append(lvl)
            print(json.dumps({"route": route, **lvl}), flush=True)
            if a.put_metrics and lvl["p50_ms"] is not None:
                from bench import put_metrics
                put_metrics(route, lvl)
    res = Path(a.results)
    (res / f"bench-matrix-{a.label}.json").write_text(json.dumps(out, indent=2))
    (res / f"bench-matrix-{a.label}.md").write_text(build_table(out))
    print("wrote", res / f"bench-matrix-{a.label}.md")


if __name__ == "__main__":
    main()
