"""Run the golden evaluation dataset against the LangGraph agent.

    .venv/bin/python evals/run_evals.py               # all cases
    .venv/bin/python evals/run_evals.py --ids GD03,GD06
    .venv/bin/python evals/run_evals.py --list
    .venv/bin/python evals/run_evals.py --ids GD09 --repeat 3   # run-to-run variation (live usage x3)

Requires the subAPI gateway and internet access (MFapi.in, Alpha Vantage).
Outcomes:
  PASS            all checks passed
  FAIL            the agent behaved incorrectly
  PROVIDER_ERROR  an external provider failed (subAPI, MFapi.in, Alpha Vantage) in a way the
                  case did not deliberately cause; excluded from the pass rate
Results are saved to traces/evals/results_<timestamp>.json; each run's trace to traces/<run_id>.json.

--repeat N (1-10, default 1) runs every selected case N times. Each run is scored separately; the
summary adds per-case pass counts and latency (mean, median, min, max), and token usage only when
subAPI reported it for every run of that case. Every repeat is a full live run: N times the model
usage and provider quota (Alpha Vantage's free tier allows ~25 requests a day).
"""

import argparse
import json
import logging
import os
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend" / "src"))
sys.path.insert(0, str(ROOT))

from agent.graph_agent import run_graph_agent  # noqa: E402
from config import load_settings  # noqa: E402
from services.structured_logging import setup_logging  # noqa: E402
from evals.checks import evaluate  # noqa: E402

DATASET = ROOT / "evals" / "golden_dataset.json"
MAX_REPEAT = 10


def repeat_count(value: str) -> int:
    """argparse type for --repeat: an integer from 1 to MAX_REPEAT."""
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"--repeat must be an integer, got {value!r}") from None
    if not 1 <= number <= MAX_REPEAT:
        raise argparse.ArgumentTypeError(f"--repeat must be between 1 and {MAX_REPEAT}, got {number}")
    return number


def latency_stats(seconds: list[float]) -> dict:
    if not seconds:
        return {}
    return {"mean_s": round(statistics.fmean(seconds), 1), "median_s": round(statistics.median(seconds), 1),
            "min_s": round(min(seconds), 1), "max_s": round(max(seconds), 1)}


def token_stats(results: list[dict]) -> dict | str:
    """Mean/total tokens only if every run reported usage; never estimated."""
    totals = [r["token_usage"]["total_tokens"] for r in results if isinstance(r.get("token_usage"), dict)]
    if not results or len(totals) != len(results):
        return f"unavailable ({len(totals)} of {len(results)} runs reported usage)"
    return {"total_tokens": sum(totals), "mean_total_tokens": round(statistics.fmean(totals))}


def metric_stats(results: list[dict]) -> dict:
    """Per-run observability metrics (Week 2 Day 4) summed/compared over the runs of one case."""
    metrics = [r.get("metrics") or {} for r in results]

    def total(key):
        values = [m.get(key) for m in metrics]
        return sum(values) if values and all(isinstance(v, int) for v in values) else None

    def span(key):
        values = [m.get(key) for m in metrics if isinstance(m.get(key), int)]
        return f"{min(values)}-{max(values)}" if values and min(values) != max(values) else (values[0] if values else None)

    usage_complete = all(m.get("usage_status") == "complete" for m in metrics) and bool(metrics)
    return {
        "model_calls": span("model_calls"),
        "tool_calls": span("tool_calls"),
        "input_tokens_mean": round(statistics.fmean([m["input_tokens"] for m in metrics])) if usage_complete else None,
        "output_tokens_mean": round(statistics.fmean([m["output_tokens"] for m in metrics])) if usage_complete else None,
        "cache_hits": total("cache_hits"),
        "retries": total("retries"),
        "grounding_verified": total("grounding_verified"),
        "grounding_potential_mismatch": total("grounding_potential_mismatch"),
        "grounding_unverifiable": total("grounding_unverifiable"),
        "distinct_tool_sequences": len({json.dumps(r["actual"]["tool_sequence"]) for r in results}),
        "statuses": sorted({r["actual"]["status"] for r in results}),
    }


def summarize_repeats(results: list[dict]) -> dict:
    """Per-case and overall statistics for a --repeat run."""
    per_case = {}
    for r in results:
        per_case.setdefault(r["id"], []).append(r)
    cases = {}
    for case_id, runs in per_case.items():
        outcomes = [r["outcome"] for r in runs]
        cases[case_id] = {
            "runs": len(runs),
            "passed": outcomes.count("PASS"),
            "failed": outcomes.count("FAIL"),
            "provider_errors": outcomes.count("PROVIDER_ERROR"),
            "outcomes": outcomes,
            "latency": latency_stats([r["seconds"] for r in runs]),
            "tokens": token_stats(runs),
            "metrics": metric_stats(runs),
        }
    return {"cases": cases, "latency": latency_stats([r["seconds"] for r in results]),
            "tokens": token_stats(results)}


def run_metrics(trace) -> dict:
    """Observability numbers for one run, copied from the trace summary (no new counters)."""
    usage, execution, grounding = trace.usage or {}, trace.execution or {}, trace.grounding or {}
    return {
        "model_calls": trace.model_call_count,
        "tool_calls": trace.tool_call_count,
        "usage_status": usage.get("usage_status"),
        "input_tokens": usage.get("input_tokens"),
        "output_tokens": usage.get("output_tokens"),
        "cost_status": (usage.get("cost") or {}).get("status"),
        "cache_hits": (execution.get("cache") or {}).get("hits"),
        "retries": execution.get("retries"),
        "provider_attempts": execution.get("provider_attempts"),
        "context_peak_estimated_tokens": (trace.context or {}).get("peak_estimated_tokens"),
        "context_trim_events": (trace.context or {}).get("trim_events"),
        "grounding_status": grounding.get("status"),
        "grounding_verified": grounding.get("verified"),
        "grounding_potential_mismatch": grounding.get("potential_mismatch"),
        "grounding_unverifiable": grounding.get("unverifiable"),
    }


def run_case(case: dict) -> dict:
    saved_env = {k: os.environ.get(k) for k in case.get("env", {})}
    os.environ.update(case.get("env", {}))
    try:
        settings = load_settings()
        started = time.perf_counter()
        result = run_graph_agent(case["question"], settings=settings)
        elapsed = time.perf_counter() - started
    finally:
        for key, value in saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    trace = result.trace
    verdict = evaluate(case, trace, result.final_answer)
    return {
        "id": case["id"],
        "category": case["category"],
        "question": case["question"],
        "expected_behavior": case["expected_behavior"],
        "outcome": verdict["outcome"],
        "failure_reasons": verdict["failure_reasons"],
        "checks": verdict["checks"],
        "actual": {
            "status": trace.status,
            "tool_sequence": [f"{t.name}({json.dumps(t.arguments, ensure_ascii=False)})->{t.status}" for t in trace.tool_calls],
            "model_calls": trace.model_call_count,
            "answer_excerpt": (result.final_answer or "")[:400],
        },
        "seconds": round(elapsed, 1),
        "token_usage": trace.token_usage,  # as reported by subAPI, or "unavailable"
        "metrics": run_metrics(trace),
        "trace_file": f"traces/{trace.run_id}.json",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="FundLens AI golden evaluation runner")
    parser.add_argument("--ids", help="Comma-separated case IDs to run (default: all)")
    parser.add_argument("--list", action="store_true", help="List cases and exit")
    parser.add_argument("--repeat", type=repeat_count, default=1,
                        help=f"Run each selected case N times (1-{MAX_REPEAT}, default 1). "
                             "Each repeat is a live run: N times the model usage and provider quota.")
    args = parser.parse_args()
    # Warnings (failed tool calls, grounding mismatches) go to stderr as structured lines (LOG_FORMAT).
    settings = load_settings()
    setup_logging(settings.log_format, logging.WARNING, settings=settings)

    cases = json.loads(DATASET.read_text())["cases"]
    if args.list:
        for c in cases:
            print(f"{c['id']}  [{c['category']}]  {c['question']}")
        return 0
    if args.ids:
        wanted = {i.strip() for i in args.ids.split(",")}
        cases = [c for c in cases if c["id"] in wanted]

    if args.repeat > 1:
        print(f"Note: --repeat {args.repeat} runs {len(cases)} case(s) {args.repeat} times each "
              f"({len(cases) * args.repeat} live agent runs). This uses about {args.repeat}x the subAPI model "
              "usage and MFapi.in / Alpha Vantage requests of a single run.\n")

    results = []
    for case in cases:
        for repetition in range(1, args.repeat + 1):
            label = case["id"] if args.repeat == 1 else f"{case['id']} #{repetition}"
            print(f"{label} ... ", end="", flush=True)
            r = run_case(case)
            if args.repeat > 1:
                r["repeat"] = repetition
            results.append(r)
            print(f"{r['outcome']:<14} {r['seconds']:>5}s  tools={len(r['actual']['tool_sequence'])}  "
                  f"model_calls={r['actual']['model_calls']}  ({case['category']})")

    passed = sum(r["outcome"] == "PASS" for r in results)
    failed = sum(r["outcome"] == "FAIL" for r in results)
    provider = sum(r["outcome"] == "PROVIDER_ERROR" for r in results)
    scored = passed + failed
    rate = f"{passed / scored * 100:.1f}%" if scored else "n/a"
    verified = f"{scored}/{len(results)} cases ({provider} not verified: provider errors)"

    for r in results:
        if r["outcome"] != "PASS":
            run_label = r["id"] + (f" #{r['repeat']}" if "repeat" in r else "")
            print(f"\n--- {r['outcome']}: {run_label} — {r['question']}")
            print(f"Expected: {r['expected_behavior']}")
            print(f"Actual:   status={r['actual']['status']}; tools={r['actual']['tool_sequence']}")
            print(f"Answer:   {r['actual']['answer_excerpt'][:300]!r}")
            print("Reasons:  " + "\n          ".join(r["failure_reasons"]))
            print(f"Trace:    {r['trace_file']}")

    print("\n" + "=" * 40)
    print(f"Total tests:     {len(results)}")
    print(f"Passed:          {passed}")
    print(f"Failed:          {failed}")
    print(f"Provider errors: {provider} (excluded from pass rate)")
    print(f"Pass rate:       {rate} (of verified cases)")
    print(f"Verified:        {verified}")
    print("=" * 40)

    repeat_summary = None
    if args.repeat > 1:
        repeat_summary = summarize_repeats(results)
        print(f"\nPer case over {args.repeat} runs (each run scored separately):")
        for case_id, c in repeat_summary["cases"].items():
            lat = c["latency"]
            tokens = c["tokens"] if isinstance(c["tokens"], str) else f"mean {c['tokens']['mean_total_tokens']} tokens"
            print(f"  {case_id:<6} passed {c['passed']}/{c['runs']}  failed {c['failed']}  "
                  f"provider errors {c['provider_errors']}  latency mean {lat['mean_s']}s median {lat['median_s']}s "
                  f"min {lat['min_s']}s max {lat['max_s']}s  {tokens}")
            m = c["metrics"]
            print(f"         model calls {m['model_calls']}  tool calls {m['tool_calls']}  "
                  f"input/output tokens (mean) {m['input_tokens_mean']}/{m['output_tokens_mean']}  "
                  f"cache hits {m['cache_hits']}  retries {m['retries']}  grounding verified "
                  f"{m['grounding_verified']} mismatch {m['grounding_potential_mismatch']} unverifiable "
                  f"{m['grounding_unverifiable']}  distinct tool sequences {m['distinct_tool_sequences']}")
        lat = repeat_summary["latency"]
        print(f"All runs: latency mean {lat['mean_s']}s, median {lat['median_s']}s, min {lat['min_s']}s, "
              f"max {lat['max_s']}s; tokens: {repeat_summary['tokens']}")

    out_dir = ROOT / "traces" / "evals"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"results_{datetime.now():%Y%m%d_%H%M%S}.json"
    out.write_text(json.dumps({"summary": {"total": len(results), "passed": passed, "failed": failed,
                                           "provider_errors": provider, "pass_rate": rate,
                                           "verified": verified,
                                           **({"repeat": args.repeat, "repeat_summary": repeat_summary}
                                              if repeat_summary else {})},
                               "results": results}, indent=2, ensure_ascii=False))
    print(f"Results saved to {out.relative_to(ROOT)}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
