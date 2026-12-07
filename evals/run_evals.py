"""Run the golden set against the live agent and print a pass/fail report."""

import argparse
import json
import os
import sys
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv
from langgraph.checkpoint.memory import InMemorySaver

from evals.grading import categorize_failure, grade_case, headline, tool_errors
from pepsight.agent.graph import DEFAULT_MAX_STEPS, AgentResult, run_agent
from pepsight.db.connection import Database
from pepsight.harness.memory import new_thread_id
from pepsight.llm import make_chat_model, model_config

EVALS_DIR = Path(__file__).resolve().parent
CASES_PATH = EVALS_DIR / "cases.yaml"
RESULTS_DIR = EVALS_DIR / "results"


def load_cases(path: Path, only: list[str]) -> list[dict[str, Any]]:
    cases = yaml.safe_load(path.read_text())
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


def run_case(conn, llm, model_name: str, case: dict[str, Any]) -> dict[str, Any]:
    expected = expected_values(conn, case)
    turns = ask_in_conversation(conn, llm, model_name, case)
    result = turns[-1]
    trace_path = result.trace.save()
    for earlier in turns[:-1]:
        earlier.trace.save()
    grade = grade_case(case, result.answer, result.outcome, result.trace, expected)
    category = categorize_failure(case, result.answer, result.outcome, result.trace, grade)
    totals = {
        key: sum(turn.trace.totals[key] for turn in turns)
        for key in ("model_calls", "tool_calls", "input_tokens", "output_tokens", "latency_ms")
    }
    totals["cost_usd"] = round(sum(turn.trace.totals["cost_usd"] for turn in turns), 6)
    return {
        "id": case["id"],
        "passed": grade.passed,
        "reason": grade.reason,
        "failure_category": category,
        "expected": expected,
        "headline": headline(result.answer),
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
    }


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
    categories = Counter(row["failure_category"] for row in rows if row["failure_category"])
    if categories:
        summary = ", ".join(f"{name} {n}" for name, n in categories.most_common())
        print(f"Failures by category: {summary}")
    recovered = sum(1 for row in rows if row["passed"] and row["tool_errors"])
    if recovered:
        print(f"Passed after recovering from tool errors: {recovered}")


def save_results(rows: list[dict[str, Any]], model_name: str) -> Path:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = RESULTS_DIR / f"eval-{stamp}.json"
    summary = {
        "model": model_name,
        "run_at": stamp,
        "passed": sum(row["passed"] for row in rows),
        "total": len(rows),
        "cases": rows,
    }
    path.write_text(json.dumps(summary, indent=2))
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description="Run PepSight's golden set.")
    parser.add_argument("--case", action="append", default=[], help="Run only this case id")
    parser.add_argument("--cases", type=Path, default=CASES_PATH)
    args = parser.parse_args()

    load_dotenv()
    config = model_config()
    llm = make_chat_model(config)
    cases = load_cases(args.cases, args.case)
    rows = []
    with Database() as conn:
        for index, case in enumerate(cases, start=1):
            print(f"[{index}/{len(cases)}] {case['id']} ...", flush=True)
            rows.append(run_case(conn, llm, config.model, case))

    print_report(rows)
    print(f"Results: {save_results(rows, config.model)}")
    return 0 if all(row["passed"] for row in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
