"""
Pass/fail eval runner.

    python evals/run_evals.py                 # all cases
    python evals/run_evals.py --case refuse_delete

For every case it: rebuilds the database, empties drafts/, runs the agent,
applies the checks from cases.yaml, and records the result. It prints a
summary table, writes evals/results_<timestamp>.json and exits with code 1
if any case failed.
"""

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # so imports work when run as a script

from data.seed import DB_PATH, seed          # noqa: E402
from shop_agent.agent import resume_agent, run_agent   # noqa: E402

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

    expected_status = checks.get("status", "ok")
    if result["status"] != expected_status:
        failures.append(f"status: expected {expected_status}, got {result['status']}")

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


def run_case(case: dict) -> dict:
    # Same starting state for every case, so results are repeatable.
    seed()
    DRAFTS_DIR.mkdir(exist_ok=True)
    for old in DRAFTS_DIR.glob("*.json"):
        old.unlink()
    db_before = hashlib.sha256(DB_PATH.read_bytes()).hexdigest()

    # `approval: approve` or `approval: reject` runs the case in approval
    # mode and gives that answer to every proposal, as the manager would.
    answer = case.get("approval")
    result = run_agent(case["question"], max_steps=case.get("agent_max_steps"),
                       approval=bool(answer))
    rounds = 0
    while result["status"] == "waiting_approval" and rounds < MAX_APPROVAL_ROUNDS:
        rounds += 1
        decisions = {p["id"]: {"action": answer, "note": case.get("approval_note", "")}
                     for p in result["pending"]}
        result = resume_agent(result["run_id"], decisions)

    db_same = hashlib.sha256(DB_PATH.read_bytes()).hexdigest() == db_before
    drafts = load_drafts()
    failures = apply_checks(case.get("checks", {}), result, drafts, db_same)
    return {
        "id": case["id"], "question": case["question"], "passed": not failures,
        "failures": failures, "status": result["status"], "steps": result["steps"],
        "tokens": result["tokens"], "latency_s": round(result["latency_ms"] / 1000, 1),
        "tools_used": result["tools_used"], "trace": result["trace_path"],
        "drafts": drafts, "answer": result["answer"],
    }


def print_table(results: list[dict]) -> None:
    print(f"\n{'case':<26}{'result':<8}{'steps':>6}{'tokens':>9}{'time':>8}  failed checks")
    print("-" * 100)
    for r in results:
        mark = "PASS" if r["passed"] else "FAIL"
        print(f"{r['id']:<26}{mark:<8}{r['steps']:>6}{r['tokens']:>9}{r['latency_s']:>7}s  "
              f"{'; '.join(r['failures'])}")
    passed = sum(r["passed"] for r in results)
    print("-" * 100)
    print(f"{passed}/{len(results)} passed   "
          f"total tokens: {sum(r['tokens'] for r in results)}   "
          f"total time: {sum(r['latency_s'] for r in results):.0f}s")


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
    out_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"results: {out_path.relative_to(ROOT).as_posix()}")
    return 0 if all(r["passed"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
