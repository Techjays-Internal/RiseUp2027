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
import time
from concurrent.futures import ThreadPoolExecutor

from common import DATA, RESULTS, percentile, read_jsonl, text_and_label
from score import OpenAICompatible, build_messages
from versions import versions


def run_level(call, texts: list[str], concurrency: int, requests: int) -> dict:
    items = [texts[i % len(texts)] for i in range(requests)]
    lat, errors = [], 0

    def one(t):
        try:
            return call(build_messages(t, []))["latency_ms"]
        except Exception:  # noqa: BLE001 - counted as an error
            return None

    started = time.time()
    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency) as ex:
        for ms in ex.map(one, items):
            if ms is None:
                errors += 1
            else:
                lat.append(ms)
    wall = time.perf_counter() - t0
    return {"started_at": round(started, 1), "ended_at": round(time.time(), 1),
            "concurrency": concurrency, "requests": requests, "errors": errors,
            "error_rate": round(errors / requests, 4), "rps": round(len(lat) / wall, 2), "wall_seconds": round(wall, 1),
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
                         "level covers whole CloudWatch minutes of its own")
    ap.add_argument("--gap-seconds", type=float, default=0,
                    help="idle time between levels, so per-minute load balancer metrics never mix two windows")
    a = ap.parse_args()

    texts = [text_and_label(r)[0] for r in read_jsonl(DATA / "test.jsonl")]
    key = os.environ.get(a.api_key_env) if a.api_key_env else None
    out = {"label": a.label, "base_url_host": a.base_url.split("/")[2], "routes": {}, "versions": versions()}
    first_window = (a.routes.split(",")[0], int(a.levels.split(",")[0]))
    for route in a.routes.split(","):
        call = OpenAICompatible(a.base_url, route, 5, key, json.loads(a.extra_body))
        first = call(build_messages(texts[0], []))["latency_ms"]
        for t in texts[1:1 + a.warmup]:
            call(build_messages(t, []))
        levels = []
        for c in (int(x) for x in a.levels.split(",")):
            if a.gap_seconds and (route, c) != first_window:
                time.sleep(a.gap_seconds)
            n = a.requests
            if a.min_seconds:
                # Size the level from a short probe so it lasts at least --min-seconds.
                probe = run_level(call, texts, c, max(c * 2, 4))
                n = max(n, int(probe["rps"] * a.min_seconds) + 1)
            r = run_level(call, texts, c, n)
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
