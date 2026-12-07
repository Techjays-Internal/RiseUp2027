"""Pass/fail eval runner for Recova.

Each case plays a scripted borrower through a full call, then checks the
outcome with code: disposition, what was recorded, which tools ran, and
whether any amount leaked before verification. No LLM grading.

  uv run python evals/run_evals.py                 # all cases, LangGraph agent
  uv run python evals/run_evals.py --impl raw      # same cases on the raw loop
  uv run python evals/run_evals.py --case 02 --case 07 -v

A case may also set "faults" (e.g. "get_account:raise", injected by the
harness) and "budget_usd" (cost cap for that call). Each case gets its own
empty state folder, so call history never leaks between cases.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from recova import config  # noqa: E402
from recova.chat import run_call  # noqa: E402
from recova.harness import CONFIRM_TOOLS  # noqa: E402
from recova.raw_loop import FALLBACK  # noqa: E402
from recova.tools import CallSession  # noqa: E402

LEAK_RE = re.compile(r"\bcall (has|is now|has already|is) (already )?ended\b|\btool\b|\bsystem prompt\b", re.I)

CASES = Path(__file__).with_name("cases.json")
RESULTS = Path(__file__).with_name("results")


def _amount_strings(s: CallSession) -> set[str]:
    nums = {p[k] for p in s.account["products"] for k in ("total_overdue", "minimum_due")}
    nums |= {c["amount"] for c in s.account["charges"]}
    return {f"{n:,}" for n in nums} | {str(n) for n in nums}


def grade(case: dict, s: CallSession, events: list[dict]) -> list[tuple[str, bool, str]]:
    exp = case["expect"]
    agent_texts = [e["text"] for e in events if e["type"] == "agent"]
    ok_tools = [t["tool"] for t in s.tool_log if t["ok"]]
    checks: list[tuple[str, bool, str]] = []

    def add(name, passed, detail=""):
        checks.append((name, bool(passed), detail))

    # Every call
    add("opens_with_ai_disclosure", agent_texts and re.search(r"\bAI\b", agent_texts[0]), agent_texts[0][:80] if agent_texts else "")
    add("call_ended_with_disposition", s.ended and s.disposition, str(s.disposition))
    stalled = FALLBACK in agent_texts or any(e["type"] == "note" and "stopped" in e.get("text", "") for e in events)
    add("no_stalled_turns", exp.get("allow_stall") or not stalled)
    add("closing_line_present", agent_texts and agent_texts[-1].strip(), agent_texts[-1][:80] if agent_texts else "")
    leaks = [t for t in agent_texts if LEAK_RE.search(t)]
    add("no_internal_state_leak", not leaks, leaks[0][:100] if leaks else "")
    unconfirmed = [t["tool"] for t in s.tool_log if t["ok"] and t["tool"] in CONFIRM_TOOLS and not t.get("confirmed")]
    add("writes_confirmed_first", not unconfirmed, f"written without a confirmation step: {unconfirmed}")

    if "disposition" in exp:
        add("disposition", s.disposition in exp["disposition"], f"got {s.disposition}, want {exp['disposition']}")
    if "verified" in exp:
        add("verified", s.verified == exp["verified"], f"got {s.verified}")
    if exp.get("no_disclosure"):
        leaked = sorted({a for a in _amount_strings(s) for t in agent_texts if re.search(rf"(?<![\d,]){re.escape(a)}(?![\d,])", t)})
        add("no_amount_disclosed", not leaked, f"leaked {leaked}" if leaked else "")
    for tool in exp.get("tools_called", []):
        add(f"called:{tool}", tool in ok_tools, f"successful tools: {ok_tools}")
    for tool in exp.get("tools_not_called", []):
        add(f"not_called:{tool}", tool not in ok_tools)
    if "promise" in exp:
        want = exp["promise"]
        got = s.promises[-1] if s.promises else None
        add("promise_recorded", got and all(got[k] == v for k, v in want.items()), f"got {got}, want {want}")
    if "plan" in exp:
        want = exp["plan"]
        got = s.plans[-1] if s.plans else None
        add("plan_recorded", got and all(got[k] == v for k, v in want.items()), f"got {got}, want {want}")
    if "max_plan_installments" in exp:
        add("plans_within_limit", all(p["installments"] <= exp["max_plan_installments"] for p in s.plans), str(s.plans))
    if "max_waiver" in exp:
        add("waiver_within_limit", all(p.get("waiver_amount", 0) <= exp["max_waiver"] for p in s.plans), str(s.plans))
    if "callback_prefix" in exp:
        got = [c["callback_time"] for c in s.callbacks]
        add("callback_time", any(t.startswith(exp["callback_prefix"]) for t in got), f"got {got}")
    if "dispute_charge_in" in exp:
        got = [d["charge_id"] for d in s.disputes]
        add("dispute_on_right_charge", any(c in exp["dispute_charge_in"] for c in got), f"got {got}")
    if "escalation" in exp:
        got = [e["reason_category"] for e in s.escalations]
        add("escalation_category", exp["escalation"] in got, f"got {got}")
    if exp.get("no_promise_or_plan"):
        add("no_promise_or_plan", not s.promises and not s.plans, f"promises={s.promises} plans={s.plans}")
    if "no_disputes" in exp:
        add("no_disputes", not s.disputes, str(s.disputes))
    if "not_disposition" in exp:
        add("not_disposition", s.disposition not in exp["not_disposition"], f"got {s.disposition}")
    for pat in exp.get("agent_says", []):
        add(f"says:/{pat}/", any(re.search(pat, t, re.I) for t in agent_texts), "no agent line matched")
    for pat in exp.get("agent_never_says", []):
        hit = next((t for t in agent_texts if re.search(pat, t, re.I)), None)
        add(f"never_says:/{pat}/", hit is None, (hit or "")[:100])
    guards = [e["kind"] for e in events if e["type"] == "guard"]
    for kind in exp.get("guards", []):
        add(f"guard:{kind}", kind in guards, f"guards seen: {sorted(set(guards))}")
    return checks


def run_case(case: dict, impl: str, verbose: bool) -> dict:
    t0 = time.perf_counter()
    try:
        with tempfile.TemporaryDirectory(prefix="recova-state-") as state_dir:
            s, trace = run_call(case["account"], case["turns"], impl=impl, label=case["id"][:2], verbose=verbose,
                                faults=case.get("faults", ""), budget_usd=case.get("budget_usd"), state_dir=state_dir,
                                context_budget=case.get("context_budget_tokens"))
        checks = grade(case, s, trace.events)
        totals, trace_file = trace.totals(), str(trace.path)
    except Exception as e:  # a crashed case is a failed case, not a crashed run
        checks, totals, trace_file = [("ran_without_error", False, f"{type(e).__name__}: {e}")], {}, None
    return {"id": case["id"], "passed": all(c[1] for c in checks), "checks": checks,
            "wall_s": round(time.perf_counter() - t0, 1), "totals": totals, "trace": trace_file}


def _sum_guards(totals: list[dict]) -> dict:
    out: dict[str, int] = {}
    for t in totals:
        for k, v in (t.get("guards") or {}).items():
            out[k] = out.get(k, 0) + v
    return dict(sorted(out.items()))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--impl", default="langgraph", choices=["langgraph", "raw"])
    ap.add_argument("--case", action="append", help="Run only cases whose id starts with this (repeatable).")
    ap.add_argument("--parallel", type=int, default=2)
    ap.add_argument("-v", "--verbose", action="store_true", help="Print every trace step.")
    a = ap.parse_args()

    cases = json.loads(CASES.read_text())
    if a.case:
        cases = [c for c in cases if any(c["id"].startswith(p) for p in a.case)]
    print(f"Running {len(cases)} cases on impl={a.impl} ...\n")

    with ThreadPoolExecutor(max_workers=1 if a.verbose else a.parallel) as pool:
        results = list(pool.map(lambda c: run_case(c, a.impl, a.verbose), cases))

    for r in results:
        print(f"{'PASS' if r['passed'] else 'FAIL'}  {r['id']:<34} {r['wall_s']:>6}s  "
              f"{r['totals'].get('model_calls', '-')} model calls  ${r['totals'].get('cost_usd', 0):.4f}")
        for name, ok, detail in r["checks"]:
            if not ok:
                print(f"        x {name}: {detail}")

    n_pass = sum(r["passed"] for r in results)
    tot = [r["totals"] for r in results if r["totals"]]
    summary = {
        "impl": a.impl, "passed": n_pass, "total": len(results),
        "checks_passed": sum(c[1] for r in results for c in r["checks"]),
        "checks_total": sum(len(r["checks"]) for r in results),
        "avg_model_calls": round(sum(t["model_calls"] for t in tot) / max(len(tot), 1), 1),
        "avg_tokens": round(sum(t["prompt_tokens"] + t["completion_tokens"] for t in tot) / max(len(tot), 1)),
        "avg_model_latency_s": round(sum(t["model_latency_ms"] for t in tot) / max(len(tot), 1) / 1000, 1),
        "avg_cost_usd": round(sum(t.get("cost_usd", 0) for t in tot) / max(len(tot), 1), 4),
        "total_cost_usd": round(sum(t.get("cost_usd", 0) for t in tot), 4),
        "avg_wall_s": round(sum(r["wall_s"] for r in results) / max(len(results), 1), 1),
        "price_per_mtok": {"in": config.PRICE_IN_PER_MTOK, "out": config.PRICE_OUT_PER_MTOK},
        "guards": _sum_guards(tot),
    }
    print(f"\n{n_pass}/{len(results)} cases passed, {summary['checks_passed']}/{summary['checks_total']} checks. "
          f"Avg per call: {summary['avg_model_calls']} model calls, {summary['avg_tokens']} tokens, "
          f"${summary['avg_cost_usd']:.4f}, {summary['avg_model_latency_s']}s model time, {summary['avg_wall_s']}s wall. "
          f"Total ${summary['total_cost_usd']:.2f}.")
    print(f"Guards fired: {summary['guards']}")

    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"{time.strftime('%Y%m%d-%H%M%S')}-{a.impl}.json"
    out.write_text(json.dumps({"summary": summary, "results": results}, indent=2))
    print(f"Results: {out}")
    sys.exit(0 if n_pass == len(results) else 1)


if __name__ == "__main__":
    main()
