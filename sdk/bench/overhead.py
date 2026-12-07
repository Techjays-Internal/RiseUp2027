"""Telltale SDK overhead benchmark (feeds M14).

Measures, against the offline mock model server running in a separate process:

- model call (OpenAI SDK, auto-instrumented L1): latency with Telltale capturing vs. the
  same call with instrumentation suppressed, interleaved call by call so drift cancels out;
- ``@telltale.capture`` on a trivial function vs. the plain function.

Reports p50/p95 and ``overhead p95 = p95(instrumented) - p95(baseline)`` per call.

    uv run python sdk/bench/overhead.py [--calls 300] [--json]
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import time

import openai
from opentelemetry import context
from opentelemetry.context import _SUPPRESS_INSTRUMENTATION_KEY

import telltale
from telltale._export import NullExporter


def pct(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round(q * (len(ordered) - 1))))]


def start_mock() -> tuple[subprocess.Popen, str]:
    proc = subprocess.Popen(
        [sys.executable, "-m", "telltale.testing", "--port", "0"],
        stdout=subprocess.PIPE,
        text=True,
    )
    url = proc.stdout.readline().strip() if proc.stdout else ""
    if not url.startswith("http"):
        proc.kill()
        raise RuntimeError("mock server did not start")
    return proc, url


def bench_model_calls(base_url: str, calls: int) -> dict[str, float]:
    client = openai.OpenAI(base_url=base_url + "/v1", api_key="bench", max_retries=0)
    msgs = [{"role": "user", "content": "benchmark prompt " * 20}]

    def one() -> float:
        t0 = time.perf_counter()
        client.chat.completions.create(model="bench-model", messages=msgs)
        return time.perf_counter() - t0

    for _ in range(20):  # warm-up both paths
        one()
    base, inst = [], []
    for _ in range(calls):
        token = context.attach(context.set_value(_SUPPRESS_INSTRUMENTATION_KEY, True))
        try:
            base.append(one())
        finally:
            context.detach(token)
        inst.append(one())
    return {
        "baseline_p50_ms": pct(base, 0.5) * 1e3,
        "baseline_p95_ms": pct(base, 0.95) * 1e3,
        "instrumented_p50_ms": pct(inst, 0.5) * 1e3,
        "instrumented_p95_ms": pct(inst, 0.95) * 1e3,
        "overhead_p95_ms": max(0.0, (pct(inst, 0.95) - pct(base, 0.95)) * 1e3),
        "overhead_median_ms": statistics.median(i - b for i, b in zip(inst, base, strict=True))
        * 1e3,
    }


def bench_decorator(calls: int) -> dict[str, float]:
    def plain(x: int) -> int:
        return x + 1

    decorated = telltale.capture(endpoint="ep_000000", kind="tool")(plain)
    p, d = [], []
    for i in range(calls):
        t0 = time.perf_counter()
        plain(i)
        t1 = time.perf_counter()
        decorated(i)
        t2 = time.perf_counter()
        p.append(t1 - t0)
        d.append(t2 - t1)
    return {
        "decorator_p50_us": pct(d, 0.5) * 1e6,
        "decorator_p95_us": pct(d, 0.95) * 1e6,
        "decorator_overhead_p95_us": max(0.0, (pct(d, 0.95) - pct(p, 0.95)) * 1e6),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--calls", type=int, default=300)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    os.environ.pop("TELLTALE_ENABLED", None)
    if not telltale.init(service="bench", manifest=None, exporter=NullExporter()):
        print("telltale.init failed", file=sys.stderr)
        return 1
    proc, url = start_mock()
    try:
        result = {"calls": args.calls, **bench_model_calls(url, args.calls)}
        result.update(bench_decorator(max(args.calls, 2000)))
    finally:
        proc.terminate()
        telltale.shutdown()
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(
            f"model call p50/p95 ... baseline {result['baseline_p50_ms']:.2f}/"
            f"{result['baseline_p95_ms']:.2f} ms, instrumented {result['instrumented_p50_ms']:.2f}/"
            f"{result['instrumented_p95_ms']:.2f} ms"
        )
        print(f"decorator p95 ....... {result['decorator_p95_us']:.1f} µs per call")
        print(f"overhead p95 ........ {result['overhead_p95_ms']:.1f} ms per call")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
