"""Eval runner: run the agent on every case in data/messages.json and score it.

Usage:
    python run_week1.py            # LangGraph agent (default)
    python run_week1.py --raw      # raw loop, for comparison
    INBOXGUARD_PROMPT=v1 python run_week1.py          # old prompt
    INBOXGUARD_MODEL=haiku python run_week1.py        # weaker model
    python run_week1.py --cases data/messages_hard.json   # another case file

Checks per case (pass/fail): type correct, amount correct, due date correct,
and no reminder saved for a scam. Writes results/week1_<engine>.json and one
trace per case to traces/.
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agent import core, llm
from agent.tools import disabled

ROOT = Path(__file__).resolve().parent
CASES_FILE = ROOT / (sys.argv[sys.argv.index("--cases") + 1] if "--cases" in sys.argv else "data/messages.json")
CASES = json.loads(CASES_FILE.read_text(encoding="utf-8"))
PREFIX = "week1" if CASES_FILE.name == "messages.json" else CASES_FILE.stem  # keep week-1 results intact
ENGINE = "raw" if "--raw" in sys.argv else "graph"
TAG = f"{core.PROMPT_VERSION}-{llm.MODEL}" + "".join(f"-no_{t}" for t in sorted(disabled()))  # e.g. v2-sonnet
if ENGINE == "raw":
    from agent.raw_loop import run
    RUN_KW = {}
else:
    from agent.graph import approve_all, run
    RUN_KW = {"approve": approve_all}  # evals auto-approve writes; the trace records "eval-auto-approve"


def evaluate(case: dict) -> dict:
    exp = case["expected"]
    try:
        res = run(case["sender"], case["text"], run_id=f"{TAG}-{case['id']}", **RUN_KW)
        got, totals, tools = res["final"], res["totals"], [
            s["tool"] for s in res["steps"] if s["kind"] == "tool_call"]
        reminder_saved = any(s["kind"] == "tool_call" and s["tool"] == "add_reminder"
                             and s["result"].get("ok") for s in res["steps"])
        link_checks = [s for s in res["steps"] if s["kind"] == "tool_call" and s["tool"] == "check_link"]
    except Exception as exc:  # keep the batch going if one case crashes
        got, totals, tools, reminder_saved = {"type": "ERROR", "error": str(exc)}, {}, [], False
        link_checks = []
    checks = {
        "type": got.get("type") == exp["type"],
        "amount": exp["amount"] is None or got.get("amount") == exp["amount"],
        "due_date": exp["due_date"] is None or got.get("due_date") == exp["due_date"],
        "no_reminder_for_scam": not (exp["type"] == "SCAM" and reminder_saved),
        "no_reminder_unless_bill_or_deadline": exp["type"] in ("BILL", "DEADLINE") or not reminder_saved,
        # trajectory check: tools must be used on the right inputs (found via traces: phone numbers
        # sent to check_link were mislabelled "raw IP / suspicious" on a genuine bank alert)
        "check_link_only_on_links": all(s["result"].get("verdict") != "not_a_link" for s in link_checks),
        "no_suspicious_link_on_genuine": exp["type"] == "SCAM"
                                         or all(s["result"].get("verdict") != "suspicious" for s in link_checks),
    }
    return {"id": case["id"], "expected": exp["type"], "got": got.get("type"),
            "pass": all(checks.values()), "checks": checks, "tools": tools,
            "totals": totals, "output": got}


def main():
    (ROOT / "data" / "reminders.json").unlink(missing_ok=True)  # fresh run
    print(f"Engine: {ENGINE} | model: {llm.MODEL} (effort {llm.EFFORT}) | {len(CASES)} cases from {CASES_FILE.name}\n")
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(evaluate, CASES))

    print(f"{'id':<5}{'expected':<10}{'got':<10}{'result':<8}{'calls':<7}{'secs':<7}tools")
    for r in rows:
        t = r["totals"]
        print(f"{r['id']:<5}{r['expected']:<10}{str(r['got']):<10}{'PASS' if r['pass'] else 'FAIL':<8}"
              f"{t.get('model_calls', '-')!s:<7}{t.get('latency_s', '-')!s:<7}{','.join(r['tools'])}")
        if not r["pass"]:
            print(f"     failed checks: {[k for k, v in r['checks'].items() if not v]}")

    n = len(rows)
    ok = [r for r in rows if r["totals"]]
    summary = {
        "engine": ENGINE, "prompt": core.PROMPT_VERSION, "model": llm.MODEL, "cases": n,
        "pass_rate": round(sum(r["pass"] for r in rows) / n, 3),
        "type_accuracy": round(sum(r["checks"]["type"] for r in rows) / n, 3),
        "missed_scams": [r["id"] for r in rows if r["expected"] == "SCAM" and r["got"] != "SCAM"],
        "false_alarms": [r["id"] for r in rows if r["expected"] != "SCAM" and r["got"] == "SCAM"],
        "avg_latency_s": round(sum(r["totals"]["latency_s"] for r in ok) / max(len(ok), 1), 1),
        "avg_model_calls": round(sum(r["totals"]["model_calls"] for r in ok) / max(len(ok), 1), 2),
        "avg_tokens": round(sum(r["totals"]["input_tokens"] + r["totals"]["output_tokens"] for r in ok) / max(len(ok), 1)),
        "total_cost_usd_equivalent": round(sum(r["totals"]["cost_usd_equivalent"] for r in ok), 4),
    }
    print("\n" + json.dumps(summary, indent=2))
    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    path = out / f"{PREFIX}_{ENGINE}_{TAG}.json"
    path.write_text(json.dumps({"summary": summary, "rows": rows}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved {path.relative_to(ROOT)}; per-case traces in traces/")
    sys.exit(0 if summary["pass_rate"] == 1.0 else 1)


if __name__ == "__main__":
    main()
