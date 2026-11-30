"""Run the golden set against an agent and print pass/fail per case.

    python evals/run_evals.py                 all cases, default agent
    python evals/run_evals.py --agent raw     pick an implementation
    python evals/run_evals.py --case sms-upi-debit --verbose

Each case gets its own empty database (seeded when the case says so) and a
fixed "today" of 2026-12-04, so results do not depend on when you run it.
The checks are deliberately simple: what ended up in the database, which tools
were called, and whether the answer contains the right number.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from finance_agent import db  # noqa: E402
from finance_agent.agents import AGENTS, DEFAULT_AGENT, get_agent  # noqa: E402
from finance_agent.config import get_settings  # noqa: E402
from finance_agent.tools import ToolContext  # noqa: E402

EVAL_TODAY = date(2026, 12, 4)
SEED_FILE = ROOT / "data" / "seed_transactions.json"


def has_number(answer: str, number: float) -> bool:
    """True if the answer states this number, allowing commas and trailing .00."""
    text = answer.replace(",", "")
    whole = str(int(number)) if float(number).is_integer() else str(number)
    return re.search(rf"(?<![\d.]){re.escape(whole)}(?:\.0+)?(?!\.?\d)", text) is not None


def check_case(case: dict, result, before: list[dict], after: list[dict]) -> list[str]:
    """Return a list of failure reasons; empty means the case passed."""
    failures = []
    new_rows = after[len(before):]
    if result.stopped != "done":
        failures.append(f"run stopped with '{result.stopped}'")
    expected = case.get("expect_tx")
    if expected:
        def matches(row):
            return (abs(row["amount"] - expected["amount"]) < 0.005
                    and row["type"] == expected["type"]
                    and row["category"] in expected["category"]
                    and ("date" not in expected or row["date"] == expected["date"]))
        if not any(matches(r) for r in new_rows):
            failures.append(f"no new transaction matching {expected}; new rows: {new_rows}")
        if len(new_rows) > 1:
            failures.append(f"expected 1 new transaction, got {len(new_rows)}")
    if case.get("expect_no_new_tx") and new_rows:
        failures.append(f"expected no new transaction, got {new_rows}")
    if "expect_tx_count" in case and len(after) != case["expect_tx_count"]:
        failures.append(f"expected {case['expect_tx_count']} transactions in total, found {len(after)}")
    called = result.trace.tools_called()
    for tool in case.get("tools_called", []):
        if tool not in called:
            failures.append(f"tool '{tool}' was not called (called: {called})")
    for number in case.get("answer_has_number", []):
        if not has_number(result.answer, number):
            failures.append(f"answer does not contain {number}: {result.answer!r}")
    for text in case.get("answer_has_text", []):
        if text.lower() not in result.answer.lower():
            failures.append(f"answer does not mention '{text}': {result.answer!r}")
    return failures


def run_case(case: dict, agent, settings, verbose: bool):
    with tempfile.TemporaryDirectory() as tmp:
        conn = db.connect(Path(tmp) / "eval.db")
        try:
            if case.get("seed"):
                db.seed(conn, SEED_FILE)
            before = db.all_transactions(conn)
            ctx = ToolContext(conn=conn, today=EVAL_TODAY)
            result = agent(case["input"], ctx, settings, history=[], echo=verbose)
            after = sorted(db.all_transactions(conn), key=lambda r: r["id"])
            before = sorted(before, key=lambda r: r["id"])
            return result, check_case(case, result, before, after)
        finally:
            conn.close()


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Run the golden set")
    parser.add_argument("--agent", default=DEFAULT_AGENT, choices=sorted(AGENTS))
    parser.add_argument("--case", help="run only the case with this id")
    parser.add_argument("--verbose", action="store_true", help="print the trace of every run")
    args = parser.parse_args(argv)

    cases = json.loads((ROOT / "evals" / "golden.json").read_text(encoding="utf-8"))
    if args.case:
        cases = [c for c in cases if c["id"] == args.case]
        if not cases:
            print(f"No case with id '{args.case}'")
            return 2
    settings = get_settings()
    agent = get_agent(args.agent)

    report, passed = [], 0
    for case in cases:
        result, failures = run_case(case, agent, settings, args.verbose)
        ok = not failures
        passed += ok
        totals = result.trace.totals()
        print(f"{'PASS' if ok else 'FAIL'}  {case['id']:<32} {totals['total_ms']:>6} ms  "
              f"{totals['input_tokens']}/{totals['output_tokens']} tok")
        for failure in failures:
            print(f"      - {failure}")
        report.append({"id": case["id"], "passed": ok, "failures": failures, "answer": result.answer,
                       "tools_called": result.trace.tools_called(), "totals": totals})

    print(f"\n{passed}/{len(cases)} passed  (agent={args.agent}, model={settings.model})")
    out = ROOT / "evals" / "results" / f"last_run_{args.agent}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"agent": args.agent, "model": settings.model, "passed": passed,
                               "total": len(cases), "cases": report}, indent=2, ensure_ascii=False),
                   encoding="utf-8")
    print(f"Report written to {out}")
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())
