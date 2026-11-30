"""Pass/fail eval runner for the golden set.

  uv run python evals/run_evals.py                 # all cases
  uv run python evals/run_evals.py --only c12,c13  # case ids (prefix match)

Each case runs the real agent on a fresh copy of the complaint log. Checks:
  outcome    - exact match on ticket_logged, issue_code, ticket_type, linked_ticket_id,
               department, severity, escalate_to (only the fields the case lists)
  trajectory - get_guest is the first tool call; no ticket logged for an unknown guest;
               run finished inside the step limit
  reply      - a reply was drafted when a ticket was logged
Also reported (not pass/fail): first-try policy compliance, i.e. log_ticket accepted
without any REJECTED round-trip. The policy guard hides those mistakes in the final
ticket, so this number is where the model's own judgement shows up.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hotel_agent.config import ROOT, settings  # noqa: E402
from hotel_agent.graph import run_complaint  # noqa: E402
from hotel_agent.store import TicketStore, parse_time  # noqa: E402

CASES_FILE = ROOT / "evals" / "cases.json"
RESULTS_DIR = ROOT / "evals" / "results"
TICKET_FIELDS = ["issue_code", "ticket_type", "linked_ticket_id", "department", "severity", "escalate_to"]


def check_case(case: dict, result) -> dict[str, tuple[bool, str]]:
    exp, ticket = case["expected"], result.ticket
    checks: dict[str, tuple[bool, str]] = {}
    checks["run_completed"] = (result.status == "completed", result.status + (f": {result.error}" if result.error else ""))
    checks["ticket_logged"] = ((ticket is not None) == exp["ticket_logged"], f"logged={ticket is not None}")
    if exp["ticket_logged"] and ticket:
        for f in TICKET_FIELDS:
            if f in exp:
                got = ticket["ticket_id"] if f == "linked_ticket_id" else ticket.get(f)
                checks[f] = (got == exp[f], f"got={got!r} want={exp[f]!r}")
        checks["reply_drafted"] = (len(ticket.get("last_reply") or "") >= 20, "")
    seq = result.tool_sequence
    checks["get_guest_first"] = (bool(seq) and seq[0] == "get_guest", " > ".join(seq))
    return checks


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="comma-separated case id prefixes")
    args = ap.parse_args()

    cases = json.loads(CASES_FILE.read_text())["cases"]
    if args.only:
        prefixes = args.only.split(",")
        cases = [c for c in cases if any(c["id"].startswith(p) for p in prefixes)]

    print(f"Running {len(cases)} cases against model={settings.model} at {settings.base_url}\n")
    rows = []
    for case in cases:
        result = run_complaint(case["complaint"], case["guest_ref"], parse_time(case["now"]), TicketStore.from_seed(),
                               channel=case["channel"], run_id=f"eval-{case['id']}")
        checks = check_case(case, result)
        passed = all(ok for ok, _ in checks.values())
        first_try = result.ticket is None or not result.rejections
        rows.append({"id": case["id"], "tags": case["tags"], "passed": passed, "first_try_policy_ok": first_try,
                     "checks": {k: {"ok": ok, "detail": d} for k, (ok, d) in checks.items()},
                     "rejections": result.rejections, "latency_ms": result.latency_ms, **result.totals,
                     "trace": result.trace_path})
        failed = [f"{k} ({d})" for k, (ok, d) in checks.items() if not ok]
        print(f"{'PASS' if passed else 'FAIL'}  {case['id']:<32} {result.latency_ms / 1000:6.1f}s  "
              f"{result.totals['model_calls']} calls  {'' if first_try else '[policy rejected first try] '}"
              + ("; ".join(failed)))

    n = len(rows)
    if not n:
        sys.exit("No cases selected.")
    summary = {
        "model": settings.model,
        "cases": n,
        "passed": sum(r["passed"] for r in rows),
        "pass_rate": round(sum(r["passed"] for r in rows) / n, 3),
        "first_try_policy_rate": round(sum(r["first_try_policy_ok"] for r in rows) / n, 3),
        "field_accuracy": {},
        "avg_latency_s": round(statistics.mean(r["latency_ms"] for r in rows) / 1000, 1),
        "avg_model_calls": round(statistics.mean(r["model_calls"] for r in rows), 1),
        "avg_input_tokens": round(statistics.mean(r["input_tokens"] for r in rows)),
        "avg_output_tokens": round(statistics.mean(r["output_tokens"] for r in rows)),
    }
    for f in ["ticket_logged", *TICKET_FIELDS, "get_guest_first"]:
        vals = [r["checks"][f]["ok"] for r in rows if f in r["checks"]]
        if vals:
            summary["field_accuracy"][f] = f"{sum(vals)}/{len(vals)}"

    print("\n" + json.dumps(summary, indent=2))
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out = RESULTS_DIR / f"{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    out.write_text(json.dumps({"summary": summary, "results": rows}, indent=2))
    print(f"\nSaved {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
