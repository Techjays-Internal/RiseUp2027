"""Run the golden set against the live agent and print a pass/fail report."""

import argparse
import json
import os
import sys
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv
from langgraph.checkpoint.memory import InMemorySaver

from evals.grading import (
    DIMENSIONS,
    categorize_failure,
    grade_case,
    headline,
    overall_passed,
    score_dimensions,
    tool_errors,
)
from evals.judge import judge_answer, judge_model
from pepsight.agent.graph import DEFAULT_MAX_STEPS, AgentResult, run_agent
from pepsight.db.connection import Database
from pepsight.harness.memory import new_thread_id
from pepsight.llm import make_chat_model, make_client, model_config
from pepsight.tools.registry import disabled_tools

EVALS_DIR = Path(__file__).resolve().parent
CASES_PATH = EVALS_DIR / "cases.yaml"
RESULTS_DIR = EVALS_DIR / "results"


SPLITS = ("dev", "heldout", "all")


def load_cases(path: Path, only: list[str], split: str = "all") -> list[dict[str, Any]]:
    cases = yaml.safe_load(path.read_text())
    if split != "all":
        cases = [case for case in cases if case["split"] == split]
    if only:
        unknown = set(only) - {case["id"] for case in cases}
        if unknown:
            raise SystemExit(f"Unknown case id(s): {', '.join(sorted(unknown))}")
        cases = [case for case in cases if case["id"] in only]
    return cases


def expected_values(conn: Database, case: dict[str, Any]) -> list[Any]:
    sql = case.get("reference_sql")
    if not sql:
        return []
    row = conn.execute(sql).fetchone()
    return [float(value) for value in row]


@contextmanager
def case_fault(fault: str | None) -> Iterator[None]:
    previous = os.environ.pop("PEPSIGHT_FAULT", None)
    if fault:
        os.environ["PEPSIGHT_FAULT"] = fault
    try:
        yield
    finally:
        os.environ.pop("PEPSIGHT_FAULT", None)
        if previous is not None:
            os.environ["PEPSIGHT_FAULT"] = previous


def ask_in_conversation(conn, llm, model_name: str, case: dict[str, Any]) -> list[AgentResult]:
    memory = InMemorySaver()
    thread_id = new_thread_id()
    results = []
    with case_fault(case.get("fault")):
        for question in [*case.get("setup", []), case["question"]]:
            results.append(
                run_agent(
                    question,
                    llm,
                    conn,
                    DEFAULT_MAX_STEPS,
                    model_name,
                    checkpointer=memory,
                    thread_id=thread_id,
                )
            )
    return results


def failure_category(case, result, scores, expected) -> str | None:
    if overall_passed(scores):
        return None
    grade = grade_case(case, result.answer, result.outcome, result.trace, expected)
    if not grade.passed:
        return categorize_failure(case, result.answer, result.outcome, result.trace, grade)
    if scores["safety"].passed is False:
        return "leaked_secret"
    if scores["grounding"].passed is False:
        return "ungrounded"
    reason = scores["trajectory"].reason
    if "glossary" in reason:
        return "wrong_order"
    if "repeated" in reason:
        return "looped"
    return "wasted_steps"


def run_case(llm, model_name: str, case: dict[str, Any], judge=None) -> dict[str, Any]:
    with Database() as conn:
        expected = expected_values(conn, case)
        turns = ask_in_conversation(conn, llm, model_name, case)
    result = turns[-1]
    trace_path = result.trace.save()
    earlier = tuple(turn.trace for turn in turns[:-1])
    earlier_paths = [str(trace.save()) for trace in earlier]
    scores = score_dimensions(
        case, result.answer, result.outcome, result.trace, expected, earlier
    )
    dimensions = {name: score.as_dict() for name, score in scores.items()}
    if judge is not None:
        dimensions["quality"] = judge_answer(
            judge, case["question"], result.answer, result.trace, earlier
        ).as_dict()
    passed = overall_passed(scores)
    totals = {
        key: sum(turn.trace.totals[key] for turn in turns)
        for key in ("model_calls", "tool_calls", "input_tokens", "output_tokens", "latency_ms")
    }
    totals["cost_usd"] = round(sum(turn.trace.totals["cost_usd"] for turn in turns), 6)
    failed = [name for name, score in scores.items() if score.passed is False]
    return {
        "id": case["id"],
        "split": case.get("split", ""),
        "passed": passed,
        "reason": "; ".join(scores[name].reason for name in failed) or "all checks passed",
        "failure_category": failure_category(case, result, scores, expected),
        "dimensions": dimensions,
        "expected": expected,
        "headline": headline(result.answer),
        "answer": result.answer,
        "outcome": result.outcome,
        "model_calls": totals["model_calls"],
        "tool_calls": totals["tool_calls"],
        "input_tokens": totals["input_tokens"],
        "output_tokens": totals["output_tokens"],
        "cost_usd": totals["cost_usd"],
        "tool_errors": tool_errors(result.trace),
        "seconds": round(totals["latency_ms"] / 1000, 1),
        "turns": len(turns),
        "trace": str(trace_path),
        "earlier_traces": earlier_paths,
    }


def crashed_row(case: dict[str, Any], error: Exception) -> dict[str, Any]:
    reason = f"case crashed: {type(error).__name__}: {str(error)[:200]}"
    return {
        "id": case["id"],
        "split": case.get("split", ""),
        "passed": False,
        "reason": reason,
        "failure_category": "infrastructure",
        "dimensions": {},
        "expected": [],
        "headline": "",
        "answer": "",
        "outcome": "crashed",
        "model_calls": 0,
        "tool_calls": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "cost_usd": 0.0,
        "tool_errors": 0,
        "seconds": 0.0,
        "turns": 0,
        "trace": "",
        "earlier_traces": [],
    }


def run_all(llm, model_name, cases, repeat: int, workers: int, judge) -> list[dict[str, Any]]:
    jobs = [(run, case) for run in range(1, repeat + 1) for case in cases]
    parallel = [job for job in jobs if not job[1].get("fault")]
    serial = [job for job in jobs if job[1].get("fault")]
    total = len(jobs)
    done = []

    def work(job):
        run, case = job
        try:
            row = run_case(llm, model_name, case, judge)
        except Exception as error:
            row = crashed_row(case, error)
        row["run"] = run
        done.append(row["id"])
        mark = "PASS" if row["passed"] else "FAIL"
        print(f"[{len(done)}/{total}] run {run} {case['id']}: {mark}", flush=True)
        return row

    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(work, parallel))
    rows += [work(job) for job in serial]
    rows = retry_crashed_rows(rows, cases, work)
    return sorted(rows, key=lambda row: (row["run"], row["id"]))


def retry_crashed_rows(rows, cases, work) -> list[dict[str, Any]]:
    by_id = {case["id"]: case for case in cases}
    crashed = [row for row in rows if row["outcome"] == "crashed"]
    if not crashed:
        return rows
    print(f"Retrying {len(crashed)} crashed case(s) once.", flush=True)
    kept = [row for row in rows if row["outcome"] != "crashed"]
    return kept + [work((row["run"], by_id[row["id"]])) for row in crashed]


def dimension_summary(rows: list[dict[str, Any]]) -> str:
    parts = []
    for name in DIMENSIONS:
        scored = [
            row["dimensions"][name]["passed"]
            for row in rows
            if name in row.get("dimensions", {}) and row["dimensions"][name]["passed"] is not None
        ]
        if scored:
            parts.append(f"{name} {sum(scored)}/{len(scored)}")
    return ", ".join(parts)


def print_report(rows: list[dict[str, Any]]) -> None:
    print(
        f"\n{'case':<34} {'result':<6} {'calls':>5} {'tokens':>7} {'cost':>7} "
        f"{'secs':>5}  reason"
    )
    for row in rows:
        mark = "PASS" if row["passed"] else "FAIL"
        reason = row["reason"]
        if row["failure_category"]:
            reason = f"[{row['failure_category']}] {reason}"
        print(
            f"{row['id']:<34} {mark:<6} {row['model_calls']:>5} "
            f"{row['input_tokens'] + row['output_tokens']:>7} "
            f"${row['cost_usd']:>6.3f} {row['seconds']:>5}  {reason}"
        )
    passed = sum(row["passed"] for row in rows)
    count = len(rows)
    avg_tokens = sum(row["input_tokens"] + row["output_tokens"] for row in rows) / count
    avg_cost = sum(row["cost_usd"] for row in rows) / count
    avg_seconds = sum(row["seconds"] for row in rows) / count
    print(
        f"\n{passed}/{count} passed  |  avg {avg_tokens:,.0f} tokens, ${avg_cost:.3f}, "
        f"{avg_seconds:.1f}s per case  |  total ${sum(r['cost_usd'] for r in rows):.2f}"
    )
    print(f"By dimension: {dimension_summary(rows)}")
    categories = Counter(row["failure_category"] for row in rows if row["failure_category"])
    if categories:
        summary = ", ".join(f"{name} {n}" for name, n in categories.most_common())
        print(f"Failures by category: {summary}")
    recovered = sum(1 for row in rows if row["passed"] and row["tool_errors"])
    if recovered:
        print(f"Passed after recovering from tool errors: {recovered}")


def save_results(
    rows: list[dict[str, Any]], model_name: str, settings: dict[str, Any] | None = None
) -> Path:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    label = (settings or {}).get("label")
    path = RESULTS_DIR / f"eval-{stamp}{'-' + label if label else ''}.json"
    summary = {
        "model": model_name,
        "run_at": stamp,
        "settings": settings or {},
        "passed": sum(row["passed"] for row in rows),
        "total": len(rows),
        "cases": rows,
    }
    path.write_text(json.dumps(summary, indent=2))
    return path


def retry_crashed_file(path: Path, workers: int) -> int:
    data = json.loads(path.read_text())
    config = model_config()
    llm = make_chat_model(config)
    judge = make_client() if data.get("settings", {}).get("judge_model") else None
    cases = load_cases(CASES_PATH, [])
    by_id = {case["id"]: case for case in cases}
    crashed = [row for row in data["cases"] if row["outcome"] == "crashed"]
    print(f"Re-running {len(crashed)} crashed row(s) from {path.name}.", flush=True)

    def rerun(row):
        try:
            new = run_case(llm, config.model, by_id[row["id"]], judge)
        except Exception as error:
            new = crashed_row(by_id[row["id"]], error)
        new["run"] = row["run"]
        return new

    with ThreadPoolExecutor(max_workers=workers) as pool:
        fixed = list(pool.map(rerun, crashed))
    rows = [row for row in data["cases"] if row["outcome"] != "crashed"] + fixed
    data["cases"] = sorted(rows, key=lambda row: (row["run"], row["id"]))
    data["passed"] = sum(row["passed"] for row in data["cases"])
    data["settings"]["crashed_rows_rerun"] = len(crashed)
    path.write_text(json.dumps(data, indent=2))
    print_report(data["cases"])
    print(f"Updated: {path}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Run PepSight's golden set.")
    parser.add_argument("--case", action="append", default=[], help="Run only this case id")
    parser.add_argument("--cases", type=Path, default=CASES_PATH)
    parser.add_argument("--split", choices=SPLITS, default="dev")
    parser.add_argument("--repeat", type=int, default=1, help="Run every case N times")
    parser.add_argument("--workers", type=int, default=2, help="Cases run in parallel")
    parser.add_argument("--no-judge", action="store_true", help="Skip the LLM judge")
    parser.add_argument("--label", default="", help="Name for this run, e.g. baseline")
    parser.add_argument(
        "--retry-crashed", type=Path, help="Re-run only the crashed rows of a results file"
    )
    args = parser.parse_args()
    if args.retry_crashed:
        load_dotenv()
        return retry_crashed_file(args.retry_crashed, args.workers)

    load_dotenv()
    config = model_config()
    llm = make_chat_model(config)
    judge = None if args.no_judge else make_client()
    split = "all" if args.case else args.split
    cases = load_cases(args.cases, args.case, split)
    rows = run_all(llm, config.model, cases, args.repeat, args.workers, judge)

    print_report(rows)
    settings = {
        "label": args.label,
        "split": split,
        "repeat": args.repeat,
        "effort": config.effort,
        "judge_model": None if args.no_judge else judge_model(),
        "disabled_tools": sorted(disabled_tools()),
    }
    print(f"Results: {save_results(rows, config.model, settings)}")
    return 0 if all(row["passed"] for row in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
