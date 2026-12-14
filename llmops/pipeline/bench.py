"""Load test: latency and throughput of every gateway route at several concurrency levels.

Sends real test-set items (same prompt as scoring) through an OpenAI-compatible endpoint (the
LiteLLM gateway on AWS, or the local Docker stack) and records p50/p95/p99 latency, requests per
second and error rate per route and concurrency level. It also prints CloudWatch Embedded Metric
Format (EMF) lines when --emf is set, so a run inside AWS (ECS task with awslogs) feeds the
dashboard without any extra API calls.

  python bench.py --base-url http://<alb>/v1 --api-key-env LITELLM_MASTER_KEY \
      --routes finance-local,nova-micro,haiku-4.5,qwen3-32b --levels 1,4,16 --requests 200
"""
from __future__ import annotations

import argparse
import json
import os
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from common import DATA, RESULTS, SYSTEM, percentile, read_jsonl, text_and_label
from score import OpenAICompatible, build_messages
from versions import versions


class SingleAttempt(OpenAICompatible):
    """One request, no retries (unlike scoring): a 429, 5xx or timeout is an error of the level and the
    latency is that of the request itself, so the load test does not hide errors or latency behind retries
    (same rule as bench_matrix.Client)."""

    def __call__(self, messages: list[dict]) -> dict:
        body = {"model": self.model, "temperature": 0, "max_tokens": self.max_tokens,
                "messages": [{"role": "system", "content": SYSTEM}, *messages], **self.extra}
        req = urllib.request.Request(self.url, data=json.dumps(body).encode(), headers=self.headers)
        t0 = time.perf_counter()
        with urllib.request.urlopen(req, timeout=120) as resp:   # any exception: counted as an error
            r = json.loads(resp.read())
        u = r.get("usage") or {}
        return {"answer": r["choices"][0]["message"].get("content") or "",
                "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                "input_tokens": u.get("prompt_tokens", 0), "output_tokens": u.get("completion_tokens", 0)}


def public_host(base_url: str) -> str:
    """Host of the endpoint as written into results: localhost as is, anything else <alb-dns>."""
    host = base_url.split("/")[2]
    return host if host.split(":")[0] in ("localhost", "127.0.0.1") else "<alb-dns>"


def run_level(call, texts: list[str], concurrency: int, requests: int,
              min_seconds: float = 0, max_seconds: float = 0, clock=time.perf_counter) -> dict:
    """Send `requests` requests with `concurrency` workers, repeating the item list.

    min_seconds: keep sending until at least this long has passed, even after `requests`.
    max_seconds: hard bound: no request starts after this long, whatever `requests` says; the
    level ends when the requests in flight return (bounded by the client timeout). The 12 Dec 2026
    drill passed --min-seconds 480 with a 5000-request count and ran 21 min: the count, not the
    time, decided the end. Now the time bound always wins.
    """
    lat, errors, sent = [], 0, 0
    lock = threading.Lock()
    t0 = clock()

    def next_item():
        nonlocal sent
        with lock:
            elapsed = clock() - t0
            if max_seconds and elapsed >= max_seconds:
                return None
            if sent >= requests and elapsed >= min_seconds:
                return None
            i, sent = sent, sent + 1
        return texts[i % len(texts)]

    def worker():
        nonlocal errors
        while (t := next_item()) is not None:
            try:
                ms = call(build_messages(t, []))["latency_ms"]
            except Exception:  # noqa: BLE001 - counted as an error
                ms = None
            with lock:
                if ms is None:
                    errors += 1
                else:
                    lat.append(ms)

    started = time.time()
    with ThreadPoolExecutor(max_workers=concurrency) as ex:
        for f in [ex.submit(worker) for _ in range(concurrency)]:
            f.result()
    wall = max(clock() - t0, 1e-9)
    return {"started_at": round(started, 1), "ended_at": round(time.time(), 1),
            "concurrency": concurrency, "requests": sent, "errors": errors,
            "error_rate": round(errors / sent, 4) if sent else 0.0, "rps": round(len(lat) / wall, 2), "wall_seconds": round(wall, 1),
            "p50_ms": round(percentile(lat, 50), 1), "p95_ms": round(percentile(lat, 95), 1),
            "p99_ms": round(percentile(lat, 99), 1), "max_ms": round(max(lat), 1) if lat else None}


def emf(route: str, r: dict) -> str:
    return json.dumps({
        "_aws": {"Timestamp": int(time.time() * 1000), "CloudWatchMetrics": [{
            "Namespace": "InfraPilot/LLMBench", "Dimensions": [["Route", "Concurrency"]],
            "Metrics": [{"Name": "P50Latency", "Unit": "Milliseconds"}, {"Name": "P95Latency", "Unit": "Milliseconds"},
                        {"Name": "RequestsPerSecond", "Unit": "Count/Second"}, {"Name": "ErrorRate", "Unit": "None"}]}]},
        "Route": route, "Concurrency": str(r["concurrency"]),
        "P50Latency": r["p50_ms"], "P95Latency": r["p95_ms"], "RequestsPerSecond": r["rps"], "ErrorRate": r["error_rate"]})


def put_metrics(route: str, r: dict) -> None:
    import boto3
    dims = [{"Name": "Route", "Value": route}, {"Name": "Concurrency", "Value": str(r["concurrency"])}]
    boto3.client("cloudwatch").put_metric_data(Namespace="InfraPilot/LLMBench", MetricData=[
        {"MetricName": "P50Latency", "Dimensions": dims, "Value": r["p50_ms"], "Unit": "Milliseconds"},
        {"MetricName": "P95Latency", "Dimensions": dims, "Value": r["p95_ms"], "Unit": "Milliseconds"},
        {"MetricName": "RequestsPerSecond", "Dimensions": dims, "Value": r["rps"], "Unit": "Count/Second"},
        {"MetricName": "ErrorRate", "Dimensions": dims, "Value": r["error_rate"], "Unit": "None"},
    ])


def level_bounds(min_seconds: float, max_seconds: float) -> tuple[float, float]:
    """(min, max) seconds of a level. With only --min-seconds the level runs that long and stops:
    a duration-based run is bounded by its duration, not by the request count."""
    if min_seconds < 0 or max_seconds < 0:
        raise SystemExit("--min-seconds and --max-seconds must not be negative")
    if max_seconds and min_seconds > max_seconds:
        raise SystemExit("--min-seconds must not exceed --max-seconds")
    return min_seconds, (max_seconds or min_seconds)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--api-key-env", default="")
    ap.add_argument("--routes", required=True, help="comma-separated gateway model names")
    ap.add_argument("--levels", default="1,4,16")
    ap.add_argument("--requests", type=int, default=200, help="requests per route and level")
    ap.add_argument("--warmup", type=int, default=3, help="unmeasured requests per route first (cold start is recorded separately)")
    ap.add_argument("--label", default="local", help="where the benchmark ran, e.g. aws-vpc, internet, mac-docker")
    ap.add_argument("--emf", action="store_true")
    ap.add_argument("--put-metrics", action="store_true", help="publish the results to CloudWatch (namespace InfraPilot/LLMBench) for the dashboard")
    ap.add_argument("--extra-body", default="{}")
    ap.add_argument("--min-seconds", type=float, default=0,
                    help="keep sending each level for at least this long (repeats the item list), so every "
                         "level covers whole CloudWatch minutes of its own; also the level's upper time bound "
                         "unless --max-seconds is given")
    ap.add_argument("--max-seconds", type=float, default=0,
                    help="hard time bound per level: no request starts after this long, whatever --requests "
                         "says (default: --min-seconds when it is set, else no bound)")
    ap.add_argument("--gap-seconds", type=float, default=0,
                    help="idle time between levels, so per-minute load balancer metrics never mix two windows")
    a = ap.parse_args()

    texts = [text_and_label(r)[0] for r in read_jsonl(DATA / "test.jsonl")]
    key = os.environ.get(a.api_key_env) if a.api_key_env else None
    out = {"label": a.label, "base_url_host": public_host(a.base_url), "routes": {}, "versions": versions()}
    first_window = (a.routes.split(",")[0], int(a.levels.split(",")[0]))
    for route in a.routes.split(","):
        extra = json.loads(a.extra_body)
        warm = OpenAICompatible(a.base_url, route, 5, key, extra)     # first request and warm-up: retried
        call = SingleAttempt(a.base_url, route, 5, key, extra)        # measured levels: never retried
        first = warm(build_messages(texts[0], []))["latency_ms"]
        for t in texts[1:1 + a.warmup]:
            warm(build_messages(t, []))
        levels = []
        for c in (int(x) for x in a.levels.split(",")):
            if a.gap_seconds and (route, c) != first_window:
                time.sleep(a.gap_seconds)
            r = run_level(call, texts, c, a.requests, *level_bounds(a.min_seconds, a.max_seconds))
            levels.append(r)
            print(json.dumps({"route": route, **r}))
            if a.emf:
                print(emf(route, r))
            if a.put_metrics:
                put_metrics(route, r)
        out["routes"][route] = {"first_request_ms": first, "levels": levels}
    path = RESULTS / f"bench-{a.label}.json"
    path.write_text(json.dumps(out, indent=2))
    print("wrote", path)


if __name__ == "__main__":
    main()
