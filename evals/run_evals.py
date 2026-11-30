"""Pass/fail eval runner.

  python -m evals.run_evals                         # offline, scripted stand-in, graph engine
  python -m evals.run_evals --engine raw
  python -m evals.run_evals --model claude          # billed: one agent run per case

Each case is a back-test: the agent is asked on a past day (`as_of`) and its answer is
scored against what actually happened, which the agent's tools could not see.

Checks for an "ok" case:
  answered    status is ok and no run error
  tools       get_forecast, get_past_errors and find_similar_days were all called
  date        the answer is for the expected day
  guardrail   no guardrail had to change the answer
  not_worse   for tmax and tmin, |corrected - actual| <= |raw - actual| + TOLERANCE_C
Checks for an "unsupported" case:
  refused     status is unsupported and no corrected values are given
Aggregate check over the answered cases:
  beats_raw   the agent's mean absolute error for tmax and tmin is not above the raw forecast's
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import statistics
from pathlib import Path
from typing import TYPE_CHECKING

from dotenv import load_dotenv

from agent.dataset import SCORED_VARS
from agent.logs import setup_logging
from agent.output import ANSWER_KEYS

if TYPE_CHECKING:
    from agent.core import AgentResult
    from agent.store import FileStore

HERE = Path(__file__).resolve().parent
TOLERANCE_C = 1.0  # about one day's typical error; the aggregate check is the stricter test
REQUIRED_TOOLS = {"get_forecast", "get_past_errors", "find_similar_days"}


def check_case(case: dict, result: AgentResult, store: FileStore) -> dict:
    """Score one agent run against its eval case and what actually happened.

    Args:
        case: One entry of ``cases.json`` (``id``, ``expect``, ``target`` and so on).
        result: The agent's run for the case's question and ``as_of`` day.
        store: The file store, used only to read the actual weather on the target day.

    Returns:
        A dict with the case ``id``, ``passed`` (all checks true), ``checks`` (name to
        bool) and ``scores`` (per variable: actual, raw, corrected and both errors).
    """
    a = result.answer
    checks: dict[str, bool] = {}
    scores: dict = {}
    if case["expect"] == "unsupported":
        checks["refused"] = a.get("status") == "unsupported" and "corrected" not in a
    else:
        checks["answered"] = a.get("status") == "ok" and result.error is None
        checks["tools"] = set(result.tool_sequence) >= REQUIRED_TOOLS
        checks["date"] = a.get("date") == case["target"]
        checks["guardrail"] = not result.guardrail_notes
        actual = store.actual(dt.date.fromisoformat(case["target"]))
        if checks["answered"] and actual:
            ok = True
            for var, key in ANSWER_KEYS.items():
                raw_err = abs(a["raw"][key] - actual[var])
                corr_err = abs(a["corrected"][key] - actual[var])
                scores[var] = {
                    "actual": actual[var],
                    "raw": a["raw"][key],
                    "corrected": a["corrected"][key],
                    "raw_err": round(raw_err, 2),
                    "corr_err": round(corr_err, 2),
                }
                if var != "precip" and corr_err > raw_err + TOLERANCE_C:
                    ok = False
            checks["not_worse"] = ok
        else:
            checks["not_worse"] = False
    return {"id": case["id"], "passed": all(checks.values()), "checks": checks, "scores": scores}


def baseline_table(cases: list[dict], store: FileStore) -> dict:
    """Mean absolute error of each no-model baseline over the answerable cases.

    Args:
        cases: The eval cases; only those expecting ``ok`` are scored.
        store: The file store holding the forecasts and the actual weather.

    Returns:
        Method name (``raw``, ``recent_bias``, ``analog``) to variable name to mean
        absolute error, rounded to two decimals.
    """
    from evals.backtest import baseline_errors

    errs: dict[str, dict[str, list[float]]] = {}
    for case in cases:
        if case["expect"] != "ok":
            continue
        target, as_of = dt.date.fromisoformat(case["target"]), dt.date.fromisoformat(case["as_of"])
        actual = store.actual(target)
        lead = (target - as_of).days
        for method, by_var in baseline_errors(store, target, lead, as_of, actual).items():
            for var, err in by_var.items():
                errs.setdefault(method, {}).setdefault(var, []).append(err)
    return {m: {v: round(statistics.fmean(x), 2) for v, x in d.items()} for m, d in errs.items()}


def main(argv: list[str] | None = None) -> int:
    """Run every eval case, print the results and write them to ``evals/results``.

    Args:
        argv: Command-line arguments; ``None`` reads them from ``sys.argv``.

    Returns:
        0 when every case passed and the agent beats the raw forecast, otherwise 1.
    """
    load_dotenv()
    setup_logging()
    from agent import engine_for
    from agent.llm import make_model
    from agent.store import FileStore

    p = argparse.ArgumentParser()
    p.add_argument("--engine", choices=["raw", "graph"], default="graph")
    p.add_argument("--model", default="scripted")
    p.add_argument("--cases", default=str(HERE / "cases.json"))
    p.add_argument("--only", help="comma-separated case ids")
    args = p.parse_args(argv)

    cases = json.loads(Path(args.cases).read_text(encoding="utf-8"))
    if args.only:
        wanted = set(args.only.split(","))
        cases = [c for c in cases if c["id"] in wanted]
    store = FileStore()
    model = make_model(args.model)
    engine = engine_for(args.engine)

    rows, latencies, tokens_in, tokens_out, cost = [], [], 0, 0, 0.0
    for case in cases:
        result = engine.run(
            case["question"], dt.date.fromisoformat(case["as_of"]), model, store=store
        )
        row = check_case(case, result, store)
        row.update(
            trace=result.trace_path,
            tools=result.tool_sequence,
            guardrail_notes=result.guardrail_notes,
            totals=result.totals,
            answer=result.answer,
        )
        rows.append(row)
        latencies.append(result.totals["wall_ms"])
        tokens_in += result.totals["input_tokens"]
        tokens_out += result.totals["output_tokens"]
        cost += result.totals["cost_usd"]
        failed = [k for k, v in row["checks"].items() if not v]
        verdict = "PASS" if row["passed"] else "FAIL"
        detail = "" if row["passed"] else "failed: " + ", ".join(failed)
        print(f"{verdict}  {case['id']:<26} {result.totals['wall_ms']:>8.0f} ms  {detail}")

    ok_rows = [r for r in rows if r["scores"]]
    agent_mae = (
        {
            v: round(statistics.fmean(r["scores"][v]["corr_err"] for r in ok_rows), 2)
            for v in SCORED_VARS
        }
        if ok_rows
        else {}
    )
    baselines = baseline_table(cases, store)
    passed = sum(r["passed"] for r in rows)
    raw_mae = baselines.get("raw", {})
    beats_raw = bool(agent_mae) and all(
        agent_mae[v] <= raw_mae.get(v, 0) for v in ("tmax", "tmin")
    )
    lat_sorted = sorted(latencies)
    summary = {
        "engine": args.engine,
        "model": model.name,
        "cases": len(rows),
        "passed": passed,
        "beats_raw": beats_raw,
        "mae_vs_actual": {"agent": agent_mae, **baselines},
        "latency_ms": {
            "mean": round(statistics.fmean(latencies), 1),
            "p95": lat_sorted[max(0, int(0.95 * len(lat_sorted)) - 1)],
        }
        if latencies
        else {},
        "tokens": {"input": tokens_in, "output": tokens_out},
        "cost_usd": round(cost, 4),
    }
    print(
        f"\n{passed}/{len(rows)} cases passed; "
        f"aggregate beats_raw: {'PASS' if beats_raw else 'FAIL'}  "
        f"engine={args.engine} model={model.name}"
    )
    print("Mean absolute error on the answered cases (C, C, mm):")
    for method, mae in summary["mae_vs_actual"].items():
        if mae:
            print(
                f"  {method:<12} tmax {mae['tmax']:.2f}  tmin {mae['tmin']:.2f}  "
                f"precip {mae['precip']:.2f}"
            )
    latency = summary["latency_ms"]
    print(
        f"latency mean {latency.get('mean')} ms, p95 {latency.get('p95')} ms; "
        f"tokens in {tokens_in} out {tokens_out}; cost ${cost:.4f}"
    )

    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", model.name)  # subapi/claude/sonnet has slashes
    out = out_dir / f"{dt.datetime.now():%Y%m%d-%H%M%S}-{args.engine}-{safe_name}.json"
    out.write_text(
        json.dumps({"summary": summary, "cases": rows}, indent=1, default=str), encoding="utf-8"
    )
    print(f"results: {out}")
    return 0 if passed == len(rows) and beats_raw else 1


if __name__ == "__main__":
    raise SystemExit(main())
