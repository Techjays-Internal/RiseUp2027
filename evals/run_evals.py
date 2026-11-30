"""Run the golden set against the live agent and print a pass/fail report."""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psycopg
import yaml
from dotenv import load_dotenv

from evals.grading import grade_case, headline
from pepsight.agent.graph import DEFAULT_MAX_STEPS, run_agent
from pepsight.db.connection import connect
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


def expected_values(conn: psycopg.Connection, case: dict[str, Any]) -> list[Any]:
    sql = case.get("reference_sql")
    if not sql:
        return []
    row = conn.execute(sql).fetchone()
    return [float(value) for value in row]


def run_case(conn, llm, model_name: str, case: dict[str, Any]) -> dict[str, Any]:
    expected = expected_values(conn, case)
    result = run_agent(case["question"], llm, conn, DEFAULT_MAX_STEPS, model_name)
    trace_path = result.trace.save()
    grade = grade_case(case, result.answer, result.outcome, result.trace, expected)
    totals = result.trace.totals
    return {
        "id": case["id"],
        "passed": grade.passed,
        "reason": grade.reason,
        "expected": expected,
        "headline": headline(result.answer),
        "outcome": result.outcome,
        "model_calls": totals["model_calls"],
        "tool_calls": totals["tool_calls"],
        "input_tokens": totals["input_tokens"],
        "output_tokens": totals["output_tokens"],
        "seconds": round(totals["latency_ms"] / 1000, 1),
        "trace": str(trace_path),
    }


def print_report(rows: list[dict[str, Any]]) -> None:
    print(f"\n{'case':<28} {'result':<6} {'calls':>5} {'tokens':>7} {'secs':>5}  reason")
    for row in rows:
        mark = "PASS" if row["passed"] else "FAIL"
        print(
            f"{row['id']:<28} {mark:<6} {row['model_calls']:>5} "
            f"{row['input_tokens']:>7} {row['seconds']:>5}  {row['reason']}"
        )
    passed = sum(row["passed"] for row in rows)
    count = len(rows)
    avg_tokens = sum(row["input_tokens"] + row["output_tokens"] for row in rows) / count
    avg_seconds = sum(row["seconds"] for row in rows) / count
    print(
        f"\n{passed}/{count} passed  |  avg {avg_tokens:,.0f} tokens, "
        f"{avg_seconds:.1f}s per case"
    )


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
    with connect() as conn:
        for index, case in enumerate(cases, start=1):
            print(f"[{index}/{len(cases)}] {case['id']} ...", flush=True)
            rows.append(run_case(conn, llm, config.model, case))

    print_report(rows)
    print(f"Results: {save_results(rows, config.model)}")
    return 0 if all(row["passed"] for row in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
