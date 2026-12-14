"""Canary / drift check: score the fixed golden set through the live gateway.

Sends every item of golden_set.jsonl (50 labelled test-split headlines) through the gateway's
OpenAI-compatible API with the same prompt as score.py, then reports accuracy, macro F1, invalid
answers, errors and latency p50/p95. With --put-metrics the numbers go to CloudWatch (namespace
InfraPilot/LLMCanary, dimension Route=<model alias>). Exit codes:

    0  PASS: macro F1 >= canary floor and within max_drop_from_baseline of the release baseline,
       error rate and p95 latency within the release.json limits
    1  FAIL: quality or latency below the limits (roll back: docs/LLMOPS-OPERATIONS.md section 6)
    2  the gateway could not be scored at all (every request failed), or the golden set was modified

    python canary.py run --base-url http://<alb-dns>/v1 --route finance-local --put-metrics
    python canary.py build-golden          # regenerate golden_set.jsonl from llmops/data/test.jsonl

The API key is read from the environment variable named by --api-key-env (default
LITELLM_MASTER_KEY); it is never printed or written to the result file.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from common import DATA, LABELS, RESULTS, metrics, parse_label, percentile, read_jsonl, sha256, text_and_label

PIPELINE = Path(__file__).resolve().parent
POLICY = PIPELINE / "release.json"
GOLDEN = PIPELINE / "golden_set.jsonl"
GOLDEN_SEED = 2026
GOLDEN_MIX = {"bearish": 15, "bullish": 15, "neutral": 20}   # balanced-ish so macro F1 is stable on 50 items


# ---------------------------------------------------------------- golden set

def select_golden(rows: list[tuple[str, str]], mix: dict[str, int] = GOLDEN_MIX, seed: int = GOLDEN_SEED) -> list[dict]:
    """Deterministic stratified sample of (text, label) rows; keeps the original index for traceability."""
    idx = list(range(len(rows)))
    random.Random(seed).shuffle(idx)
    picked: list[int] = []
    for label, k in mix.items():
        picked += [i for i in idx if rows[i][1] == label][:k]
    return [{"id": f"test-{i:04d}", "text": rows[i][0], "label": rows[i][1]} for i in sorted(picked)]


def build_golden(out: Path = GOLDEN) -> list[dict]:
    rows = [text_and_label(r) for r in read_jsonl(DATA / "test.jsonl")]
    golden = select_golden(rows)
    with open(out, "w") as f:
        for g in golden:
            f.write(json.dumps(g, ensure_ascii=False) + "\n")
    return golden


def offline_baseline(golden: list[dict], score_file: Path) -> dict:
    """Golden-set metrics of a model from its full test-split score file (same items, no new requests)."""
    items = json.loads(score_file.read_text())["items"]
    sel = [items[int(g["id"].split("-")[1])] for g in golden]
    assert all(s["gold"] == g["label"] for s, g in zip(sel, golden, strict=True)), "score file does not match the golden set"
    m = metrics([s["gold"] for s in sel], [s["pred"] for s in sel])
    return {"accuracy": m["accuracy"], "macro_f1": m["macro_f1"], "n": m["n"]}


# ---------------------------------------------------------------- canary

def evaluate(golden: list[dict], call: Callable[[list[dict]], dict], concurrency: int = 2) -> dict:
    """Score the golden set with `call(messages) -> {"answer", "latency_ms"}`; errors count as invalid answers."""
    def one(g: dict) -> dict:
        try:
            r = call([{"role": "user", "content": g["text"]}])
            return {"id": g["id"], "gold": g["label"], "pred": parse_label(r.get("answer", "")),
                    "latency_ms": r.get("latency_ms")}
        except Exception as e:
            return {"id": g["id"], "gold": g["label"], "pred": None, "latency_ms": None, "error": str(e)[:200]}

    with ThreadPoolExecutor(max_workers=concurrency) as ex:
        items = list(ex.map(one, golden))
    lat = [i["latency_ms"] for i in items if i["latency_ms"] is not None]
    m = metrics([i["gold"] for i in items], [i["pred"] for i in items])
    errors = sum(1 for i in items if i.get("error"))
    return {"n": m["n"], "accuracy": m["accuracy"], "macro_f1": m["macro_f1"],
            "invalid_answers": m["invalid_answers"], "errors": errors, "error_rate": round(errors / m["n"], 4),
            "latency_ms": {"p50": round(percentile(lat, 50), 1), "p95": round(percentile(lat, 95), 1)},
            "per_class_f1": {c: m["per_class"][c]["f1"] for c in LABELS}, "items": items}


def judge(result: dict, policy: dict) -> tuple[int, list[str]]:
    c = policy["canary"]
    if result["errors"] == result["n"]:
        return 2, [f"all {result['n']} requests failed"]
    fails = []
    if result["macro_f1"] < c["floor"]:
        fails.append(f"macro F1 {result['macro_f1']:.4f} < floor {c['floor']}")
    if "baseline_macro_f1" in c and c["baseline_macro_f1"] - result["macro_f1"] > c["max_drop_from_baseline"] + 1e-9:
        fails.append(f"drift: macro F1 {result['macro_f1']:.4f} is more than {c['max_drop_from_baseline']} "
                     f"below the baseline {c['baseline_macro_f1']}")
    if result["error_rate"] > c["max_error_rate"]:
        fails.append(f"error rate {result['error_rate']:.3f} > {c['max_error_rate']}")
    if result["latency_ms"]["p95"] > c["max_p95_ms"]:
        fails.append(f"p95 latency {result['latency_ms']['p95']:.0f} ms > {c['max_p95_ms']} ms")
    return (1 if fails else 0), fails


def metric_data(result: dict, route: str, passed: bool) -> list[dict]:
    dims = [{"Name": "Route", "Value": route}]
    now = datetime.now(UTC)
    rows = [("MacroF1", result["macro_f1"], "None"), ("Accuracy", result["accuracy"], "None"),
            ("InvalidAnswers", result["invalid_answers"], "Count"), ("Errors", result["errors"], "Count"),
            ("LatencyP50", result["latency_ms"]["p50"], "Milliseconds"),
            ("LatencyP95", result["latency_ms"]["p95"], "Milliseconds"),
            ("ErrorRate", result["error_rate"], "None"), ("CanaryPass", 1 if passed else 0, "Count")]
    return [{"MetricName": n, "Dimensions": dims, "Timestamp": now, "Value": float(v), "Unit": u} for n, v, u in rows]


def put_metrics(cloudwatch, namespace: str, data: list[dict]) -> None:
    cloudwatch.put_metric_data(Namespace=namespace, MetricData=data)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build-golden", help="regenerate golden_set.jsonl from the (git-ignored) test split")
    b.add_argument("--baseline", type=Path, default=RESULTS / "qwen2.5-1.5b-ft-q4-test-0shot.json")
    r = sub.add_parser("run", help="score the golden set through the gateway")
    r.add_argument("--base-url", default=os.environ.get("LLM_GATEWAY_URL", "http://localhost:4000/v1"))
    r.add_argument("--route", default="", help="gateway model alias (default from release.json)")
    r.add_argument("--api-key-env", default="", help="NAME of the env var holding the gateway key")
    r.add_argument("--golden", type=Path, default=GOLDEN)
    r.add_argument("--policy", type=Path, default=POLICY)
    r.add_argument("--concurrency", type=int, default=2)
    r.add_argument("--max-tokens", type=int, default=5)
    r.add_argument("--put-metrics", action="store_true", help="publish results to CloudWatch")
    r.add_argument("--region", default=os.environ.get("AWS_REGION", "us-east-1"))
    r.add_argument("--out", type=Path, default=None, help="write the full result (per item) as JSON")
    a = ap.parse_args(argv)

    if a.cmd == "build-golden":
        golden = build_golden()
        print(f"wrote {len(golden)} items to {GOLDEN.name}")
        if a.baseline.is_file():
            print("offline baseline on the golden set:", json.dumps(offline_baseline(golden, a.baseline)))
        return 0

    policy = json.loads(a.policy.read_text())
    c = policy["canary"]
    route = a.route or c["default_route"]
    key_env = a.api_key_env or c["api_key_env"]
    expected = c.get("golden_set_sha256")
    if expected and a.golden == GOLDEN and sha256(a.golden) != expected:
        print("golden_set.jsonl does not match golden_set_sha256 in release.json: refusing to run", file=sys.stderr)
        return 2
    golden = read_jsonl(a.golden)
    from score import OpenAICompatible
    call = OpenAICompatible(a.base_url, route, a.max_tokens, os.environ.get(key_env), {})
    t0 = time.perf_counter()
    result = evaluate(golden, call, a.concurrency)
    code, fails = judge(result, policy)
    summary = {k: result[k] for k in ("n", "accuracy", "macro_f1", "invalid_answers", "errors", "latency_ms")}
    if "baseline_macro_f1" in c:
        summary["drift_vs_baseline"] = round(result["macro_f1"] - c["baseline_macro_f1"], 4)
    summary.update(route=route, wall_seconds=round(time.perf_counter() - t0, 1),
                   status=("PASS", "FAIL", "ERROR")[code], reasons=fails,
                   checked_at=datetime.now(UTC).isoformat(timespec="seconds"))
    print(json.dumps(summary))
    if a.out:
        a.out.write_text(json.dumps({**summary, "items": result["items"]}, indent=2))
    if a.put_metrics:
        import boto3
        put_metrics(boto3.client("cloudwatch", region_name=a.region), c["namespace"],
                    metric_data(result, route, code == 0))
        print(f"published {len(metric_data(result, route, code == 0))} metrics to {c['namespace']} (Route={route})")
    print(f"CANARY: {summary['status']}" + (f" ({'; '.join(fails)})" if fails else ""))
    return code


if __name__ == "__main__":
    sys.exit(main())
