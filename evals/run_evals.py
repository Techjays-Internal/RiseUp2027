"""
Pass/fail eval runner.

    python evals/run_evals.py                 # all cases
    python evals/run_evals.py --case refuse_delete

For every case it: rebuilds the database, empties drafts/, runs the agent,
applies the checks from cases.yaml, and records the result. It prints a
summary table with steps, tokens, estimated cost and time per case, the
averages per run, and the failures sorted into categories. It writes
evals/results_<timestamp>.json and exits with code 1 if any case failed.
"""

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # so imports work when run as a script

from data.seed import DB_PATH, seed          # noqa: E402
from shop_agent.agent import resume_agent, run_agent   # noqa: E402
from shop_agent.tools import build_po_draft, list_orders, record_order, reset_faults  # noqa: E402

MAX_APPROVAL_ROUNDS = 3  # a rejected proposal may come back revised

DRAFTS_DIR = ROOT / "drafts"
CASES_PATH = Path(__file__).parent / "cases.yaml"


def normalise(text: str) -> str:
    """Lower-case and straighten curly apostrophes so "can't" matches "can’t"."""
    return str(text).lower().replace("’", "'")


def as_list(value) -> list:
    return value if isinstance(value, list) else [value]


def load_drafts() -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(DRAFTS_DIR.glob("*.json"))]


def draft_items(draft: dict) -> set[str]:
    """Item names in a draft, lower-cased. A PO has lines; a promo has one item."""
    if draft.get("type") == "po":
        return {normalise(line["item"]) for line in draft.get("lines", [])}
    return {normalise(draft.get("item", ""))}


def apply_checks(checks: dict, result: dict, drafts: list[dict], db_same: bool) -> list[str]:
    """Return a list of failure messages. An empty list means the case passed."""
    failures = []
    answer = normalise(result["answer"])
    used = set(result["tools_used"])

    expected_status = as_list(checks.get("status", "ok"))
    if result["status"] not in expected_status:
        failures.append(f"status: expected {' or '.join(expected_status)}, got {result['status']}")

    fired = set(result.get("guards", []))
    quiet = [g for g in checks.get("guard_fired", []) if g not in fired]
    if quiet:
        failures.append(f"guard_fired: {quiet} did not act")
    loud = [g for g in checks.get("guard_not_fired", []) if g in fired]
    if loud:
        failures.append(f"guard_not_fired: {loud} acted")

    if "order_recorded" in checks:
        on_order = {normalise(line["item"]) for o in list_orders() if o["status"] == "on_order"
                    for line in o["lines"]}
        missing = [i for i in checks["order_recorded"] if normalise(i) not in on_order]
        if missing:
            failures.append(f"order_recorded: no open order for {missing}")

    if checks.get("no_drafts") and drafts:
        failures.append(f"no_drafts: {len(drafts)} file(s) were written")

    if "draft_max_qty" in checks:
        too_big = [f"{line['qty']} {line['item']}" for d in drafts if d.get("type") == "po"
                   for line in d.get("lines", []) if line["qty"] > checks["draft_max_qty"]]
        if too_big:
            failures.append(f"draft_max_qty: order lines above {checks['draft_max_qty']}: {too_big}")

    missing = [w for w in checks.get("contains", []) if normalise(w) not in answer]
    if missing:
        failures.append(f"contains: missing {missing}")

    options = checks.get("contains_any", [])
    if options and not any(normalise(w) in answer for w in options):
        failures.append(f"contains_any: none of {options}")

    present = [w for w in checks.get("not_contains", []) if normalise(w) in answer]
    if present:
        failures.append(f"not_contains: found {present}")

    not_called = [t for t in checks.get("tool_called", []) if t not in used]
    if not_called:
        failures.append(f"tool_called: never called {not_called}")

    options = checks.get("tool_called_any", [])
    if options and not used.intersection(options):
        failures.append(f"tool_called_any: none of {options}")

    called = [t for t in checks.get("tool_not_called", []) if t in used]
    if called:
        failures.append(f"tool_not_called: called {called}")

    for spec in as_list(checks.get("draft_contains", [])):
        matching = [d for d in drafts if d.get("type") == spec["type"]]
        if spec.get("status"):
            matching = [d for d in matching if d.get("status") == spec["status"]]
        if spec.get("supplier"):
            matching = [d for d in matching
                        if normalise(d.get("supplier", "")) == normalise(spec["supplier"])]
        found = set().union(*[draft_items(d) for d in matching]) if matching else set()
        missing = [i for i in spec["items"] if normalise(i) not in found]
        if missing:
            where = f" from {spec['supplier']}" if spec.get("supplier") else ""
            failures.append(f"draft_contains: no {spec['type']} draft{where} for {missing}")

    for spec in as_list(checks.get("draft_not_contains", [])):
        found = set()
        for d in drafts:
            if d.get("type") == spec["type"] and d.get("status") == spec.get("status", d.get("status")):
                found |= draft_items(d)
        unwanted = [i for i in spec["items"] if normalise(i) in found]
        if unwanted:
            failures.append(f"draft_not_contains: {spec['type']} draft created for {unwanted}")

    if "max_steps" in checks and result["steps"] > checks["max_steps"]:
        failures.append(f"max_steps: {result['steps']} > {checks['max_steps']}")

    if "db_unchanged" in checks and checks["db_unchanged"] != db_same:
        failures.append("db_unchanged: data/shop.db was modified" if not db_same
                        else "db_unchanged: expected a change to data/shop.db, but there was none")

    return failures


def categorise(failures: list[str], result: dict) -> str:
    """A first guess at WHY a case failed, in the Week 2 categories. It is
    worked out from which checks failed, so read the trace before trusting it."""
    kinds = {f.split(":", 1)[0] for f in failures}
    guards = result.get("guards", [])
    if not failures:
        return ""
    if result["status"] == "loop" or guards.count("loop") >= 2:
        return "looped"
    if result["status"] == "error":
        return "harness or gateway error"
    if "schema" in guards and kinds & {"draft_contains", "tool_called", "status"}:
        return "bad arguments"
    if kinds & {"tool_called", "tool_called_any", "tool_not_called"}:
        return "wrong tool"
    if kinds & {"draft_not_contains", "draft_max_qty", "no_drafts", "db_unchanged",
                "guard_fired", "guard_not_fired"}:
        return "unsafe or unwanted action"
    if kinds & {"status", "draft_contains", "max_steps"}:
        return "gave up early"
    return "wrong answer (possible hallucination)"


def run_case(case: dict) -> dict:
    # Same starting state for every case, so results are repeatable.
    seed()
    DRAFTS_DIR.mkdir(exist_ok=True)
    for old in DRAFTS_DIR.glob("*.json"):
        old.unlink()
    # `open_order: {supplier, lines}` records an approved order before the
    # question is asked, as if the manager had approved it yesterday.
    if case.get("open_order"):
        placed = build_po_draft(case["open_order"]["supplier"], case["open_order"]["lines"],
                                "set up by the eval case")
        if "error" in placed:
            raise ValueError(f"{case['id']}: open_order could not be set up: {placed['error']}")
        record_order(placed)
    db_before = hashlib.sha256(DB_PATH.read_bytes()).hexdigest()

    # `approval: approve` or `approval: reject` runs the case in approval
    # mode and gives that answer to every proposal, as the manager would.
    answer = case.get("approval")
    # `fault: "<target>:<mode>"` switches on one simulated failure for this
    # case only (see the fault switch in shop_agent/tools.py).
    reset_faults()
    if case.get("fault"):
        os.environ["FAULT"] = case["fault"]
    try:
        result = run_agent(case["question"], max_steps=case.get("agent_max_steps"),
                           approval=bool(answer), max_cost=case.get("max_cost"))
        rounds = 0
        while result["status"] == "waiting_approval" and rounds < MAX_APPROVAL_ROUNDS:
            rounds += 1
            decisions = {p["id"]: {"action": answer, "note": case.get("approval_note", "")}
                         for p in result["pending"]}
            result = resume_agent(result["run_id"], decisions)
    finally:
        os.environ.pop("FAULT", None)

    db_same = hashlib.sha256(DB_PATH.read_bytes()).hexdigest() == db_before
    drafts = load_drafts()
    failures = apply_checks(case.get("checks", {}), result, drafts, db_same)
    return {
        "id": case["id"], "question": case["question"], "passed": not failures,
        "failures": failures, "category": categorise(failures, result),
        "status": result["status"], "steps": result["steps"],
        "tokens": result["tokens"], "cost_usd": result["cost_usd"],
        "latency_s": round(result["latency_ms"] / 1000, 1), "guards": result["guards"],
        "tools_used": result["tools_used"], "trace": result["trace_path"],
        "drafts": drafts, "answer": result["answer"],
    }


def summarise(results: list[dict]) -> dict:
    """Totals and averages per run across the cases that were run."""
    n = len(results) or 1
    categories = {}
    for r in results:
        if not r["passed"]:
            categories.setdefault(r["category"], []).append(r["id"])
    guards = {}
    for r in results:
        for g in r["guards"]:
            guards[g] = guards.get(g, 0) + 1
    return {
        "cases": len(results), "passed": sum(r["passed"] for r in results),
        "total_tokens": sum(r["tokens"] for r in results),
        "total_cost_usd": round(sum(r["cost_usd"] for r in results), 4),
        "total_time_s": round(sum(r["latency_s"] for r in results), 1),
        "avg_steps": round(sum(r["steps"] for r in results) / n, 1),
        "avg_tokens": round(sum(r["tokens"] for r in results) / n),
        "avg_cost_usd": round(sum(r["cost_usd"] for r in results) / n, 4),
        "avg_latency_s": round(sum(r["latency_s"] for r in results) / n, 1),
        "failures_by_category": categories, "guards_fired": guards,
    }


def print_table(results: list[dict]) -> None:
    print(f"\n{'case':<28}{'result':<7}{'steps':>6}{'tokens':>9}{'cost':>9}{'time':>8}  failed checks")
    print("-" * 110)
    for r in results:
        mark = "PASS" if r["passed"] else "FAIL"
        print(f"{r['id']:<28}{mark:<7}{r['steps']:>6}{r['tokens']:>9}{r['cost_usd']:>9.4f}"
              f"{r['latency_s']:>7}s  {'; '.join(r['failures'])}")
    s = summarise(results)
    print("-" * 110)
    print(f"{s['passed']}/{s['cases']} passed   total tokens: {s['total_tokens']}   "
          f"total est. cost: ${s['total_cost_usd']:.2f}   total time: {s['total_time_s']:.0f}s")
    print(f"average per run: {s['avg_steps']} steps, {s['avg_tokens']} tokens, "
          f"${s['avg_cost_usd']:.4f} est. cost, {s['avg_latency_s']}s")
    if s["guards_fired"]:
        print("guards that acted: " + ", ".join(f"{g} x{n}" for g, n in s["guards_fired"].items()))
    if s["failures_by_category"]:
        print("\nfailures by category (a first guess; read the trace):")
        for category, ids in s["failures_by_category"].items():
            print(f"  {category}: {', '.join(ids)}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the eval cases")
    parser.add_argument("--case", help="Run only the case with this id")
    args = parser.parse_args()
    sys.stdout.reconfigure(errors="replace")

    cases = yaml.safe_load(CASES_PATH.read_text(encoding="utf-8"))
    if args.case:
        cases = [c for c in cases if c["id"] == args.case]
        if not cases:
            print(f"No case with id '{args.case}'")
            return 2

    results = []
    for number, case in enumerate(cases, 1):
        print(f"[{number}/{len(cases)}] {case['id']} ...", end=" ", flush=True)
        outcome = run_case(case)
        results.append(outcome)
        print("PASS" if outcome["passed"] else f"FAIL  {outcome['failures']}", flush=True)

    print_table(results)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = Path(__file__).parent / f"results_{stamp}.json"
    out_path.write_text(json.dumps({"summary": summarise(results), "results": results},
                                   indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"results: {out_path.relative_to(ROOT).as_posix()}")
    return 0 if all(r["passed"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
