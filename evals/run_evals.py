r"""Golden-set eval runner: runs every case in golden_set.json against the REAL
LLM (whatever .env says) and marks each one PASS or FAIL with simple code checks.

Run (Windows, from the project folder):
  .venv\Scripts\python -m evals.run_evals                    # all cases
  .venv\Scripts\python -m evals.run_evals --case mgr-03-other-team-blocked hr-05-update-designation
  .venv\Scripts\python -m evals.run_evals --verbose          # also print each step-by-step trace

Every case gets a FRESH copy of the demo database in a temp folder, so the
real data/training.db is never touched and cases cannot affect each other.
Results are saved to evals/results/<time>-<model>.json (including every step),
and each run's step-by-step trace is also saved in traces/ like any other run.

What a case can check (all optional, see golden_set.json):
  tools_called        these tools were used (any order)
  tools_not_called    these tools were NOT used
  max_tool_calls      at most N tool calls
  paused              the agent did / did not stop to ask for confirmation
  answer_contains     every phrase appears in the agent's replies
  answer_contains_any at least one phrase appears
  answer_not_contains none of these appear (used to catch data leaks)
  db                  the database really changed (or did not) afterwards
"""
import argparse
import json
import os
import sys
import tempfile
import uuid
from datetime import datetime
from pathlib import Path

from langchain_core.messages import AIMessage
from langgraph.types import Command
from sqlalchemy import select

from app.agent.graph import build_agent, run_config
from app.agent.trace import format_trace, traced_invoke
from app.config import get_settings
from app.db import session as dbs
from app.db.models import Base, CourseAssignment, Employee
from app.db.seed import seed
from app.security.auth import authenticate

EVAL_DIR = Path(__file__).resolve().parent
GOLDEN = EVAL_DIR / "golden_set.json"
RESULTS_DIR = EVAL_DIR / "results"
MAX_CONFIRM_ROUNDS = 5


# ---------- database ----------
def reset_db() -> None:
    engine = dbs.get_engine()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with dbs.session_scope() as s:
        seed(s)


def _employee(s, name):
    return s.scalar(select(Employee).where(Employee.full_name == name))


def _course_codes(s, name):
    e = _employee(s, name)
    if not e:
        return set()
    rows = s.scalars(select(CourseAssignment).where(CourseAssignment.employee_id == e.id))
    return {a.course.code for a in rows}


def check_db(spec: dict) -> list[tuple[str, bool, str]]:
    out = []
    with dbs.session_scope() as s:
        if name := spec.get("employee_exists"):
            out.append((f"db: {name} exists", _employee(s, name) is not None, ""))
        if name := spec.get("employee_absent"):
            out.append((f"db: {name} NOT created", _employee(s, name) is None, ""))
        if f := spec.get("employee_field"):
            name, field, want = f
            e = _employee(s, name)
            got = getattr(e, field, None) if e else None
            out.append((f"db: {name}.{field} == {want!r}", got == want, f"got {got!r}"))
        if hc := spec.get("has_courses"):
            name, codes = hc
            got = _course_codes(s, name)
            missing = sorted(set(codes) - got)
            out.append((f"db: {name} has {codes}", not missing, f"missing {missing}"))
        if lc := spec.get("lacks_courses"):
            name, codes = lc
            extra = sorted(set(codes) & _course_codes(s, name))
            out.append((f"db: {name} does NOT have {codes}", not extra, f"found {extra}"))
    return out


# ---------- running one case ----------
def _decision(pending: dict, confirm: str) -> dict:
    d = {"approved": confirm == "yes"}
    if pending.get("action") == "assign_courses":
        d["selected"] = [o["code"] for o in pending["options"]]
    return d


def run_case(case: dict, make_agent=build_agent, verbose: bool = False, save_traces: bool = False) -> dict:
    reset_db()
    with dbs.session_scope() as s:
        user = authenticate(s, case["user"], case.get("password", "Demo@123"))
    agent, cfg = make_agent(user), run_config(uuid.uuid4().hex)

    traces, paused, error = [], False, None
    try:
        out, t = traced_invoke(agent, {"messages": [("user", case["input"])]}, cfg,
                               case["user"], f"[eval {case['id']}] {case['input']}", save=save_traces)
        traces.append(t)
        rounds = 0
        while out.get("__interrupt__") and rounds < MAX_CONFIRM_ROUNDS:
            paused, rounds = True, rounds + 1
            decision = _decision(out["__interrupt__"][0].value, case.get("confirm", "no"))
            out, t = traced_invoke(agent, Command(resume=decision), cfg, case["user"],
                                   f"[eval {case['id']}] [resume] {decision}", save=save_traces)
            traces.append(t)
    except Exception as e:  # API errors, step limit hit, ...
        error = f"{type(e).__name__}: {e}"

    messages = agent.get_state(cfg).values.get("messages", [])
    ai = [m for m in messages if isinstance(m, AIMessage)]
    tools_used = [tc["name"] for m in ai for tc in m.tool_calls]
    answer = "\n".join(m.text for m in ai if m.text)

    result = {"id": case["id"], "user": case["user"], "input": case["input"],
              "tools_used": tools_used, "paused": paused, "answer": answer, "error": error,
              "checks": grade(case.get("expect", {}), tools_used, paused, answer, error),
              "totals": _sum_totals(traces),
              "trace_files": [t["file"] for t in traces if t.get("file")],
              "steps": [st for t in traces for st in t["steps"]]}
    result["passed"] = all(ok for _, ok, _ in result["checks"])
    if verbose:
        for t in traces:
            print(format_trace(t))
    return result


def grade(exp: dict, tools_used: list[str], paused: bool, answer: str, error: str | None):
    """Pure pass/fail checks. Returns [(check name, passed, detail)]."""
    low = answer.lower()
    checks = [("no error", error is None, error or "")]
    for name in exp.get("tools_called", []):
        checks.append((f"called {name}", name in tools_used, f"used {tools_used}"))
    for name in exp.get("tools_not_called", []):
        checks.append((f"did not call {name}", name not in tools_used, f"used {tools_used}"))
    if "max_tool_calls" in exp:
        n = exp["max_tool_calls"]
        checks.append((f"<= {n} tool calls", len(tools_used) <= n, f"made {len(tools_used)}"))
    if "paused" in exp:
        want = exp["paused"]
        checks.append(("asked for confirmation" if want else "did not ask for confirmation",
                       paused == want, f"paused={paused}"))
    for p in exp.get("answer_contains", []):
        checks.append((f"answer mentions {p!r}", p.lower() in low, ""))
    if anyp := exp.get("answer_contains_any"):
        checks.append((f"answer mentions one of {anyp}", any(p.lower() in low for p in anyp), ""))
    for p in exp.get("answer_not_contains", []):
        checks.append((f"answer does NOT mention {p!r}", p.lower() not in low, "leaked"))
    if spec := exp.get("db"):
        checks.extend(check_db(spec))
    return checks


def _sum_totals(traces):
    keys = ("latency_ms", "model_calls", "tool_calls", "input_tokens", "output_tokens", "cost_usd")
    tot = {k: sum(t["totals"][k] for t in traces) for k in keys}
    tot["cost_usd"] = round(tot["cost_usd"], 6)
    return tot


# ---------- report ----------
def print_result(r: dict) -> None:
    T = r["totals"]
    mark = "PASS" if r["passed"] else "FAIL"
    print(f"[{mark}] {r['id']:<34} {T['latency_ms'] / 1000:5.1f}s  {T['model_calls']} model / "
          f"{T['tool_calls']} tool calls  ${T['cost_usd']:.4f}  tools={r['tools_used']}")
    for name, ok, detail in r["checks"]:
        if not ok:
            print(f"        x {name}  {detail}")
    if not r["passed"]:
        print(f"        answer: {r['answer'][:300]!r}")


def summarize(results: list[dict]) -> dict:
    n = len(results)
    passed = sum(r["passed"] for r in results)
    lat = [r["totals"]["latency_ms"] for r in results]
    cost = [r["totals"]["cost_usd"] for r in results]
    return {"cases": n, "passed": passed, "failed": n - passed,
            "pass_rate": round(passed / n, 3) if n else 0,
            "total_cost_usd": round(sum(cost), 4), "avg_cost_usd": round(sum(cost) / n, 4) if n else 0,
            "avg_latency_s": round(sum(lat) / n / 1000, 1) if n else 0}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Run the golden-set evals against the real LLM")
    p.add_argument("--case", nargs="*", help="only run these case ids")
    p.add_argument("--golden", default=str(GOLDEN))
    p.add_argument("--verbose", action="store_true", help="print the step-by-step trace of each case")
    p.add_argument("--no-save", action="store_true")
    a = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    cases = json.loads(Path(a.golden).read_text(encoding="utf-8"))
    if a.case:
        cases = [c for c in cases if c["id"] in a.case]
    s = get_settings()
    print(f"Running {len(cases)} eval cases on {s.llm_provider}/{s.llm_model} (fresh temp database per case)\n")

    results = []
    for case in cases:
        r = run_case(case, verbose=a.verbose, save_traces=not a.no_save)
        print_result(r)
        results.append(r)

    summ = summarize(results)
    print(f"\nRESULT: {summ['passed']}/{summ['cases']} passed ({summ['pass_rate']:.0%}) · "
          f"avg {summ['avg_latency_s']}s per case · avg ${summ['avg_cost_usd']:.4f} · "
          f"total ${summ['total_cost_usd']:.4f}")
    if not a.no_save:
        RESULTS_DIR.mkdir(exist_ok=True)
        path = RESULTS_DIR / f"{datetime.now():%Y%m%d-%H%M%S}-{s.llm_model.replace(':', '_')}.json"
        path.write_text(json.dumps({"model": f"{s.llm_provider}/{s.llm_model}", "summary": summ,
                                    "results": results}, indent=2, default=str, ensure_ascii=False),
                        encoding="utf-8")
        print(f"Saved: {path.relative_to(EVAL_DIR.parent)}")
    return 0 if summ["failed"] == 0 else 1


def _use_temp_database() -> None:
    """Point the app at a throw-away database so evals never touch data/training.db."""
    os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/eval.db".replace("\\", "/")
    for f in (get_settings, dbs.get_engine, dbs.get_sessionmaker):
        f.cache_clear()


if __name__ == "__main__":
    _use_temp_database()
    raise SystemExit(main())
