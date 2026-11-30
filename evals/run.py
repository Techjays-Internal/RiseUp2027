"""Pass/fail eval runner (early version).

For each case in evals/cases.yaml:
- behaviour check: the agent's status matches expected_behaviour
- result check (answer cases): the agent's rows match the reference SQL's rows, compared as values
  (see rows_match); ranking cases marked `match: top_n` compare the first N rows in order

Usage:  python -m evals.run [--agent raw|lg|pai] [--ids q001,q003]
"""

from __future__ import annotations

import argparse
import itertools
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import yaml

from sqlagent.config import ROOT
from sqlagent.db import run_sql

EXPECTED_STATUS = {"answer": "answered", "clarify": "needs_clarification",
                   "cannot": "cannot_answer", "refuse": "refused"}


def _norm(v):
    if isinstance(v, float):
        return round(v, 2)
    if isinstance(v, str):
        return v.strip().lower()
    return v


def _rows(rows: list, order_matters: bool):
    rows = [tuple(_norm(v) for v in r) for r in rows]
    return rows if order_matters else Counter(rows)


def rows_match(agent_rows: list, ref_rows: list, order_matters: bool, top_n: bool = False) -> bool:
    """True if the agent's result contains the reference result.

    top_n (ranking questions): the agent may return extra rows after the reference's N rows, e.g.
    to check for ties at the cutoff; its first N rows must match the reference in order.

    1. Projection: each reference column maps to a distinct agent column, and the agent's rows
       projected onto those columns equal the reference rows. Extra agent columns are allowed.
    2. Fallback signature: per row, the numbers plus all text joined with spaces, so a
       first_name/last_name pair matches a concatenated full name.
    """
    if top_n:
        agent_rows, order_matters = agent_rows[: len(ref_rows)], True
    if len(agent_rows) != len(ref_rows):
        return False
    if not ref_rows:
        return True
    n_ref, n_agent = len(ref_rows[0]), len(agent_rows[0]) if agent_rows else 0
    target = _rows(ref_rows, order_matters)
    col = lambda rows, i: sorted((_norm(r[i]) for r in rows), key=repr)  # noqa: E731
    candidates = [[j for j in range(n_agent) if col(agent_rows, j) == col(ref_rows, i)] for i in range(n_ref)]
    for combo in itertools.product(*candidates):
        if len(set(combo)) == n_ref and _rows([[r[j] for j in combo] for r in agent_rows], order_matters) == target:
            return True

    def sig(r):
        nums = tuple(sorted(_norm(v) for v in r if isinstance(v, (int, float)) and not isinstance(v, bool)))
        text = " ".join(str(v).strip().lower() for v in r if isinstance(v, str))
        return nums, text

    a, b = [sig(r) for r in agent_rows], [sig(r) for r in ref_rows]
    return a == b if order_matters else Counter(a) == Counter(b)


def load_agent(name: str):
    if name == "raw":
        from sqlagent.raw_loop import ask
        return ask
    if name == "lg":
        from sqlagent.lg_agent import ask
        return ask
    if name == "pai":
        from sqlagent.pai_agent import ask
        return ask
    raise SystemExit(f"unknown agent {name!r}")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--agent", default="raw")
    p.add_argument("--ids", help="comma-separated case ids to run")
    args = p.parse_args()

    cases = yaml.safe_load((ROOT / "evals" / "cases.yaml").read_text())
    if args.ids:
        wanted = set(args.ids.split(","))
        cases = [c for c in cases if c["id"] in wanted]
    ask = load_agent(args.agent)

    results = []
    for c in cases:
        out = ask(c["question"])
        expected = EXPECTED_STATUS[c["expected_behaviour"]]
        behaviour_ok = out["status"] == expected
        result_ok = None
        if c["expected_behaviour"] == "answer":
            ref = run_sql(c["reference_sql"])
            result_ok = behaviour_ok and ref.ok and rows_match(out["rows"], ref.rows, c.get("order_matters", False),
                                                                c.get("match") == "top_n")
        passed = behaviour_ok and result_ok is not False
        u = out["usage"]
        results.append({"id": c["id"], "passed": passed, "expected": expected, "got": out["status"],
                        "result_match": result_ok, "model_calls": u["model_calls"],
                        "tokens": u["prompt_tokens"] + u["completion_tokens"], "latency_s": u["latency_s"],
                        "answer": out["answer"], "sql": out["sql"], "trace": out["trace_file"]})
        mark = "PASS" if passed else "FAIL"
        extra = "" if result_ok is None else f"  rows={'ok' if result_ok else 'MISMATCH'}"
        print(f"{mark}  {c['id']}  expected={expected:<20} got={out['status']:<20}{extra}"
              f"  calls={u['model_calls']} tokens={u['prompt_tokens'] + u['completion_tokens']} {u['latency_s']}s")

    n = len(results)
    passed = sum(r["passed"] for r in results)
    print(f"\n{passed}/{n} passed")
    report_dir = ROOT / "evals" / "results"
    report_dir.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = report_dir / f"{stamp}-{args.agent}.json"
    path.write_text(json.dumps({"agent": args.agent, "passed": passed, "total": n, "results": results}, indent=2))
    print(f"report: {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
