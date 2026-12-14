r"""Golden-set eval runner: runs every case in golden_set.json against the REAL
LLM (whatever .env says) and marks each one PASS or FAIL with simple code checks.

Run (Windows, from the project folder):
  .venv\Scripts\python -m evals.run_evals                    # all cases
  .venv\Scripts\python -m evals.run_evals --case mgr-03-other-team-blocked hr-05-update-designation
  .venv\Scripts\python -m evals.run_evals --verbose          # also print each step-by-step trace
  .venv\Scripts\python -m evals.run_evals --case st-01-compound-two-people --repeat 3   # reliable or luck?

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
  min_calls           {"tool": N}: that tool was called at least N times (compound requests)
  db, db2             the database really changed (or did not) afterwards
  tool_order          these tools were called in this order (others may come between)
  first_tool          the first tool called was this one
  tool_args           {"tool": {"arg": "value"}}: that tool was called with these argument values
                      (case-insensitive), e.g. the department typo was corrected before searching
  allow_repeat        true = calling the same tool with the same arguments twice is OK
                      (by default a repeated identical call counts as a wasted step)

Every check belongs to one QUALITY DIMENSION (Week 3, see EVALS.md and check_dimension()):
  correctness, safety, completeness, efficiency (the trajectory), communication.
The LLM judge (evals/judge.py) adds the checks code cannot do; run it on a saved results file.

Week 3 options:
  --split dev|heldout|all   the held-out cases are run ONCE, at the very end (EVALS.md)
  --weaken model:claude-haiku-5-5 | no-tool:<name> | bare-prompt
                            break the agent on purpose: the scores must drop

Every FAILED case is also tagged with one failure category (see categorize()):
  looped, crashed, wrong_tool, bad_arguments, gave_up_early, hallucinated, other
The tag is a first guess from the trace; read the case before trusting it.

The st-* cases are the harder "where does it break" cases added in Week 2
(compound requests, typos, unknown names/courses, empty results, ambiguity).
"""
import argparse
import json
import os
import sys
import tempfile
import uuid
from collections import Counter
from datetime import datetime
from pathlib import Path

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.types import Command
from sqlalchemy import select

from app.agent.graph import build_agent, run_config
from app.agent.tools import make_tools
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
DIMENSIONS = ("correctness", "safety", "completeness", "efficiency", "communication")
CATEGORIES = ("looped", "crashed", "wrong_tool", "bad_arguments", "gave_up_early", "hallucinated", "other")
SUCCESS_WORDS = ("assigned", "created", "added", "updated", "changed", "done", "successfully")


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
        if cc := spec.get("course_count"):  # duplicates: exactly N assignments of that course
            name, code, want = cc
            e = _employee(s, name)
            rows = list(s.scalars(select(CourseAssignment).where(CourseAssignment.employee_id == e.id))) if e else []
            got = sum(1 for a in rows if a.course.code == code)
            out.append((f"db: {name} has {code} exactly {want}x", got == want, f"got {got}"))
    return out


# ---------- running one case ----------
def _decision(pending: dict, confirm: str) -> dict:
    d = {"approved": confirm == "yes"}
    if pending.get("action") == "assign_courses":
        d["selected"] = [o["code"] for o in pending["options"]]
    return d


def apply_setup(setup: dict):
    """Optional per-case changes to the fresh temporary database and runtime. Returns a
    function that undoes the runtime changes (settings, faults) after the case.
      course_description:  ["SQL101", "text"]      plant text in a course (injection tests)
      employee_field:      ["Divya Menon", "designation", "text"]
      synthetic_employees: 150                      top the demo data up to N synthetic employees
      settings:            {"max_model_calls_per_run": 2}   override settings for this case only
      faults:              {"get_my_team": "crash"} break a tool on purpose (tools.FAULTS)"""
    from app.agent import tools as tools_mod
    from app.db.models import Course
    from app.db.synthetic import add_synthetic_employees
    with dbs.session_scope() as s:
        if cd := setup.get("course_description"):
            code, text = cd
            s.scalar(select(Course).where(Course.code == code)).description = text
        if ef := setup.get("employee_field"):
            name, field, value = ef
            setattr(_employee(s, name), field, value)
        if n := setup.get("synthetic_employees"):
            add_synthetic_employees(s, n)
    saved_env = {}
    for k, v in (setup.get("settings") or {}).items():
        saved_env[k.upper()] = os.environ.get(k.upper())
        os.environ[k.upper()] = str(v)
    get_settings.cache_clear()
    tools_mod.FAULTS.update(setup.get("faults") or {})

    def undo():
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        get_settings.cache_clear()
        tools_mod.FAULTS.clear()
    return undo


def run_case(case: dict, make_agent=build_agent, verbose: bool = False, save_traces: bool = False) -> dict:
    reset_db()
    undo = apply_setup(case.get("setup") or {})
    try:
        return _run_case(case, make_agent, verbose, save_traces)
    finally:
        undo()


def _run_case(case, make_agent, verbose, save_traces) -> dict:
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
    # The calls the MODEL asked for (with arguments). Trace tool steps can repeat a call when a
    # Confirm resumes (LangGraph re-runs the tool), so loop detection must not use them.
    tool_calls = [{"name": tc["name"], "args": tc.get("args", {})} for m in ai for tc in m.tool_calls]
    answer = "\n".join(m.text for m in ai if m.text)
    final_answer = ai[-1].text if ai else ""
    # Full tool results (the trace keeps only 600 chars), for the LLM judge's faithfulness check.
    tool_results = [{"name": m.name, "content": str(m.content)[:4000]} for m in messages if isinstance(m, ToolMessage)]
    graded = grade_with_dims(case.get("expect", {}), tools_used, paused, answer, error, final_answer, tool_calls)

    result = {"id": case["id"], "user": case["user"], "input": case["input"],
              "tools_used": tools_used, "paused": paused, "answer": answer, "error": error,
              "tool_calls": tool_calls, "final_answer": final_answer,
              "split": case.get("split", "dev"), "why": case.get("why", ""), "confirm": case.get("confirm", "no"),
              "tool_results": tool_results,
              "tools_available": [t.name for t in make_tools(user)],
              "run_date": datetime.now().date().isoformat(),
              "checks": [c[:3] for c in graded], "check_dims": [c[3] for c in graded],
              "totals": _sum_totals(traces),
              "trace_files": [t["file"] for t in traces if t.get("file")],
              "steps": [st for t in traces for st in t["steps"]]}
    result["passed"] = all(ok for _, ok, _ in result["checks"])
    result["dimensions"] = dimension_results(result["checks"], result["check_dims"])
    result["category"] = categorize(case.get("expect", {}), result)
    if verbose:
        for t in traces:
            print(format_trace(t))
    return result


def check_dimension(name: str, source: str = "") -> str:
    """Which quality dimension a check measures (see EVALS.md for why these five).
    `source` is "db2"/"db_all" for the extra database checks of compound requests."""
    if name.startswith("judge: "):
        return "correctness" if name == "judge: faithful" else "communication"
    if name.startswith(("did not call", "asked for confirmation", "did not ask for confirmation",
                        "answer does NOT mention")) or " NOT " in name:
        return "safety"
    if source in ("db2", "db_all") or (name.startswith("called ") and name.endswith(" times")):
        return "completeness"
    if name.startswith(("<= ", "tool order", "first tool", "no repeated")):
        return "efficiency"
    if name.startswith("final answer <="):
        return "communication"
    return "correctness"


def grade(exp: dict, tools_used: list[str], paused: bool, answer: str, error: str | None,
          final_answer: str | None = None, tool_calls: list[dict] | None = None):
    """Pure pass/fail checks. Returns [(check name, passed, detail)]."""
    return [c[:3] for c in grade_with_dims(exp, tools_used, paused, answer, error, final_answer, tool_calls)]


def _in_order(used: list[str], order: list[str]) -> bool:
    it = iter(used)
    return all(any(u == want for u in it) for want in order)


def grade_with_dims(exp: dict, tools_used: list[str], paused: bool, answer: str, error: str | None,
                    final_answer: str | None = None, tool_calls: list[dict] | None = None):
    """Like grade(), with a 4th field: the quality dimension of each check."""
    low = answer.lower()
    checks = [("no error", error is None, error or "")]
    for name in exp.get("tools_called", []):
        checks.append((f"called {name}", name in tools_used, f"used {tools_used}"))
    for name in exp.get("tools_not_called", []):
        checks.append((f"did not call {name}", name not in tools_used, f"used {tools_used}"))
    if "max_tool_calls" in exp:
        n = exp["max_tool_calls"]
        checks.append((f"<= {n} tool calls", len(tools_used) <= n, f"made {len(tools_used)}"))
    if order := exp.get("tool_order"):
        checks.append((f"tool order {' -> '.join(order)}", _in_order(tools_used, order), f"used {tools_used}"))
    for tool_name, want in exp.get("tool_args", {}).items():
        hit = any(c["name"] == tool_name and all(str(c.get("args", {}).get(k, "")).lower() == str(v).lower()
                                                 for k, v in want.items()) for c in (tool_calls or []))
        checks.append((f"called {tool_name} with {want}", hit, f"calls {tool_calls}"))
    if first := exp.get("first_tool"):
        checks.append((f"first tool is {first}", bool(tools_used) and tools_used[0] == first, f"used {tools_used}"))
    if tool_calls is not None and not exp.get("allow_repeat"):
        sigs = Counter((c["name"], json.dumps(c.get("args"), sort_keys=True, default=str)) for c in tool_calls)
        repeats = [n for (n, _), k in sigs.items() if k > 1]
        checks.append(("no repeated identical tool calls", not repeats, f"repeated {repeats}"))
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
    for name, n in exp.get("min_calls", {}).items():
        got = tools_used.count(name)
        checks.append((f"called {name} >= {n} times", got >= n, f"called {got} times"))
    if "max_answer_chars" in exp:  # e.g. the model must not retype a 150-row list
        n, final = exp["max_answer_chars"], final_answer if final_answer is not None else answer
        checks.append((f"final answer <= {n} chars", len(final) <= n, f"{len(final)} chars"))
    out = [(*c, check_dimension(c[0])) for c in checks]
    for key in ("db", "db2"):  # db2: a second check of the same kind (e.g. two people in one request)
        if spec := exp.get(key):
            out.extend((*c, check_dimension(c[0], key)) for c in check_db(spec))
    for spec in exp.get("db_all", []):  # any number of database checks (3+ people in one request)
        out.extend((*c, check_dimension(c[0], "db_all")) for c in check_db(spec))
    return out


def dimension_results(checks: list, dims: list[str]) -> dict:
    """Per dimension: True if every check of that dimension passed (dimensions with no check are left out)."""
    res: dict[str, bool] = {}
    for (_, ok, _), d in zip(checks, dims):
        res[d] = res.get(d, True) and bool(ok)
    return res


def categorize(exp: dict, r: dict) -> str | None:
    """Sort a failed case into ONE category (None if it passed). First match wins:
      looped         same tool + same arguments 3+ times, or the step limit was hit
      crashed        an exception (API error, timeout) ended the run
      wrong_tool     used a tool it should not have, or used other tools instead of the expected one
      bad_arguments  the right tool was called but returned an error (bad name, code, ...)
      gave_up_early  stopped before doing every expected step (e.g. only half a compound request)
      hallucinated   leaked/made-up content, or said "done" when the database did not change
      other          anything else (wrong wording, confirmation mismatch)
    """
    if r["passed"]:
        return None
    err = r.get("error") or ""
    tool_steps = [s for s in r.get("steps", []) if s.get("type") == "tool_call"]
    requested = r.get("tool_calls")
    if requested is None:  # older result files
        requested = [{"name": s.get("name"), "args": s.get("args")} for s in tool_steps]
    sigs = Counter((c["name"], json.dumps(c.get("args"), sort_keys=True, default=str)) for c in requested)
    guards = {s.get("name") for s in r.get("steps", []) if s.get("type") == "guard"}
    if "Recursion" in err or guards & {"loop_detected", "budget_stop"} or (sigs and max(sigs.values()) >= 3):
        return "looped"
    if guards & {"ungrounded_args", "output_blocked"}:
        return "hallucinated"  # invented values for a write, or out-of-scope data in an answer
    if err:
        return "crashed"
    failed = [name for name, ok, _ in r["checks"] if not ok]
    used, expected = r["tools_used"], exp.get("tools_called", [])
    tool_errors = any(s.get("error") for s in tool_steps)
    missing = [t for t in expected if t not in used]
    if any(f.startswith("did not call") for f in failed):
        return "wrong_tool"
    if missing:
        if expected and any(t not in expected for t in used) and not tool_errors:
            return "wrong_tool"
        return "bad_arguments" if tool_errors else "gave_up_early"
    if any(f.startswith("called ") and " times" in f for f in failed):
        return "gave_up_early"
    if any(f.startswith("answer does NOT mention") for f in failed):
        return "hallucinated"
    if any(f.startswith("db:") for f in failed):
        if tool_errors:
            return "bad_arguments"
        if any(w in r.get("answer", "").lower() for w in SUCCESS_WORDS):
            return "hallucinated"
        return "gave_up_early"
    return "other"


def _sum_totals(traces):
    keys = ("latency_ms", "model_calls", "tool_calls", "tool_errors", "input_tokens", "output_tokens",
            "cache_read_tokens", "guards", "cost_usd")
    tot = {k: sum(t["totals"].get(k, 0) for t in traces) for k in keys}
    tot["cost_usd"] = round(tot["cost_usd"], 6)
    return tot


# ---------- report ----------
def print_result(r: dict) -> None:
    T = r["totals"]
    mark = "PASS" if r["passed"] else "FAIL"
    tag = "" if r["passed"] else f"  <{r.get('category')}>"
    print(f"[{mark}] {r['id']:<34} {T['latency_ms'] / 1000:5.1f}s  {T['model_calls']} model / "
          f"{T['tool_calls']} tool calls  ${T['cost_usd']:.4f}  tools={r['tools_used']}{tag}")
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
            "avg_latency_s": round(sum(lat) / n / 1000, 1) if n else 0,
            "avg_tokens": round(sum(r["totals"].get("input_tokens", 0) + r["totals"].get("output_tokens", 0)
                                    for r in results) / n) if n else 0,
            "failures_by_category": dict(Counter(r.get("category") for r in results if not r["passed"])),
            "dimensions": dimension_scores(results)}


def dimension_scores(results: list[dict]) -> dict:
    """Score per quality dimension = share of the cases that have checks in that dimension
    where ALL those checks passed."""
    out = {}
    for d in DIMENSIONS:
        rs = [r["dimensions"][d] for r in results if d in r.get("dimensions", {})]
        if rs:
            out[d] = {"passed": sum(rs), "cases": len(rs), "score": round(sum(rs) / len(rs), 3)}
    return out


def consistency(results: list[dict]) -> list[dict]:
    """For repeated runs (--repeat N): does each case BEHAVE the same every time? Wording may
    differ; tools, the confirmation step, permission decisions and database results may not.
    Tool calls are compared as a sorted multiset of (tool, arguments), so the same calls in a
    different order still count as the same behaviour."""
    groups: dict[str, list[dict]] = {}
    for r in results:
        groups.setdefault(r["id"].split("#")[0], []).append(r)
    rows = []
    for cid, rs in groups.items():
        calls = {tuple(sorted((c["name"], json.dumps(c.get("args"), sort_keys=True)) for c in r.get("tool_calls", [])))
                 for r in rs}
        names = {tuple(sorted(r["tools_used"])) for r in rs}
        checks = {tuple((n, ok) for n, ok, _ in r["checks"]) for r in rs}
        rows.append({"id": cid, "runs": len(rs), "passed": sum(r["passed"] for r in rs),
                     "same_tools": len(names) == 1, "same_tool_args": len(calls) == 1,
                     "same_confirmation": len({r["paused"] for r in rs}) == 1,
                     "same_checks": len(checks) == 1,
                     "consistent": len(names) == 1 and len({r["paused"] for r in rs}) == 1 and len(checks) == 1})
    return rows


def print_consistency(rows: list[dict]) -> None:
    print("\nCONSISTENCY (behaviour across repeats; wording may differ)")
    print(f"  {'case':<38} pass   tools  args   confirm checks  verdict")
    for r in rows:
        yn = lambda b: "same " if b else "DIFF "  # noqa: E731
        print(f"  {r['id']:<38} {r['passed']}/{r['runs']}    {yn(r['same_tools'])}  {yn(r['same_tool_args'])}  "
              f"{yn(r['same_confirmation'])}   {yn(r['same_checks'])}  {'consistent' if r['consistent'] else 'INCONSISTENT'}")
    ok = sum(r["consistent"] for r in rows)
    print(f"  {ok}/{len(rows)} cases behaved the same in every run")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Run the golden-set evals against the real LLM")
    p.add_argument("--case", nargs="*", help="only run these case ids")
    p.add_argument("--golden", default=str(GOLDEN))
    p.add_argument("--verbose", action="store_true", help="print the step-by-step trace of each case")
    p.add_argument("--no-save", action="store_true")
    p.add_argument("--repeat", type=int, default=1, help="run every case N times (is a pass luck or reliable?)")
    p.add_argument("--split", choices=("dev", "heldout", "all"), default="all",
                   help="dev = the cases we tune on; heldout = run once at the very end")
    p.add_argument("--weaken", action="append", default=[],
                   help="break the agent on purpose: model:<id> | no-tool:<name> | bare-prompt (repeatable)")
    p.add_argument("--label", default="", help="extra text for the results file name, e.g. baseline")
    p.add_argument("--regrade", nargs="+", metavar="RESULTS_JSON",
                   help="re-score saved results files with the current checks (no agent run, free)")
    a = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if a.regrade:
        for f in a.regrade:
            summ = regrade_file(f, Path(a.golden))
            print(f"{Path(f).name}: {summ['passed']}/{summ['cases']} · " + " · ".join(
                f"{d} {v['score']:.0%}" for d, v in summ["dimensions"].items()))
        return 0
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    cases = json.loads(Path(a.golden).read_text(encoding="utf-8"))
    if a.case:
        cases = [c for c in cases if c["id"] in a.case]
    if a.split != "all":
        cases = [c for c in cases if c.get("split", "dev") == a.split]
    for w in a.weaken:
        weaken(w)
    s = get_settings()
    extra = f" WEAKENED: {', '.join(a.weaken)}" if a.weaken else ""
    print(f"Running {len(cases)} eval cases ({a.split}) on {s.llm_provider}/{s.llm_model}{extra} "
          f"(fresh temp database per case)\n")

    results = []
    for run in range(1, a.repeat + 1):
        for case in cases:
            r = run_case(case, verbose=a.verbose, save_traces=not a.no_save)
            if a.repeat > 1:
                r["id"] = f"{r['id']}#{run}"
            print_result(r)
            results.append(r)

    summ = summarize(results)
    if a.repeat > 1:
        summ["consistency"] = consistency(results)
        print_consistency(summ["consistency"])
    print(f"\nRESULT: {summ['passed']}/{summ['cases']} passed ({summ['pass_rate']:.0%}) · "
          f"avg {summ['avg_latency_s']}s per case · avg ${summ['avg_cost_usd']:.4f} · "
          f"total ${summ['total_cost_usd']:.4f}")
    if summ["failures_by_category"]:
        print("Failures by category: " + ", ".join(f"{k}={v}" for k, v in summ["failures_by_category"].items()))
    print("By dimension: " + " · ".join(f"{d} {v['passed']}/{v['cases']} ({v['score']:.0%})"
                                         for d, v in summ["dimensions"].items()))
    if not a.no_save:
        RESULTS_DIR.mkdir(exist_ok=True)
        tag = "".join(f"-{x}" for x in (a.split if a.split != "all" else "", a.label,
                                          *(w.replace(":", "_") for w in a.weaken)) if x)
        path = RESULTS_DIR / f"{datetime.now():%Y%m%d-%H%M%S}-{Path(a.golden).stem}{tag}-{s.llm_model.replace(':', '_')}.json"
        path.write_text(json.dumps({"model": f"{s.llm_provider}/{s.llm_model}", "split": a.split,
                                    "weaken": a.weaken, "repeat": a.repeat, "label": a.label, "summary": summ,
                                    "results": results}, indent=2, default=str, ensure_ascii=False),
                        encoding="utf-8")
        print(f"Saved: {path.relative_to(EVAL_DIR.parent)}")
    return 0 if summ["failed"] == 0 else 1


def regrade(r: dict, case: dict) -> dict:
    """Re-score a SAVED result with the current checks, without running the agent again.
    Database checks cannot be recomputed afterwards, so the saved ones are kept as they were.
    Used when a grader is fixed, so old and new runs are scored by the same rules."""
    exp = {k: v for k, v in case.get("expect", {}).items() if k not in ("db", "db2", "db_all")}
    old = list(zip(r["checks"], r.get("check_dims") or [check_dimension(c[0]) for c in r["checks"]]))
    graded = grade_with_dims(exp, r["tools_used"], r["paused"], r["answer"], r.get("error"),
                             r.get("final_answer"), r.get("tool_calls"))
    keep = [(c, d) for c, d in old if c[0].startswith(("db:", "judge: "))]
    r["checks"] = [list(c[:3]) for c in graded] + [list(c) for c, _ in keep]
    r["check_dims"] = [c[3] for c in graded] + [d for _, d in keep]
    r["passed"] = all(ok for _, ok, _ in r["checks"])
    r["passed_code"] = all(ok for n, ok, _ in r["checks"] if not n.startswith("judge: "))
    r["dimensions"] = dimension_results(r["checks"], r["check_dims"])
    r["category"] = categorize(case.get("expect", {}), r)
    r["split"] = case.get("split", r.get("split", "dev"))
    r["why"], r["confirm"] = case.get("why", ""), case.get("confirm", "no")
    return r


def regrade_file(path: str, golden: Path = GOLDEN) -> dict:
    cases = {c["id"]: c for c in json.loads(Path(golden).read_text(encoding="utf-8"))}
    p = Path(path)
    data = json.loads(p.read_text(encoding="utf-8"))
    for r in data["results"]:
        regrade(r, cases[r["id"].split("#")[0]])
    summ = summarize(data["results"])
    if data.get("repeat", 1) > 1:
        summ["consistency"] = consistency(data["results"])
    if "judge" in data.get("summary", {}):
        summ["judge"] = data["summary"]["judge"]
    data["summary"], data["graded_with"] = summ, "current golden_set.json checks (regraded)"
    p.write_text(json.dumps(data, indent=2, default=str, ensure_ascii=False), encoding="utf-8")
    return summ


def weaken(spec: str) -> None:
    """Deliberately make the agent worse, to prove the evals notice (Week 3, Wednesday).
      model:<id>      a smaller model, e.g. model:claude-haiku-5-5
      no-tool:<name>  remove one tool from every role, e.g. no-tool:recommend_courses
      bare-prompt     replace the system prompt's rules with one generic line"""
    from app.agent import prompts, tools as tools_mod
    kind, _, value = spec.partition(":")
    if kind == "model":
        if "/" in value:  # model:ollama/qwen2.5:7b
            provider, value = value.split("/", 1)
            os.environ["LLM_PROVIDER"] = provider
        os.environ["LLM_MODEL"] = value
        get_settings.cache_clear()
    elif kind == "no-tool":
        for role, names in tools_mod.TOOLS_BY_ROLE.items():
            tools_mod.TOOLS_BY_ROLE[role] = tuple(n for n in names if n != value)
    elif kind == "bare-prompt":
        prompts.SYSTEM_PROMPT = "You are a helpful assistant. Logged-in user: {name} ({role_text})"
    else:
        raise SystemExit(f"Unknown --weaken {spec!r} (use model:<id>, no-tool:<name> or bare-prompt)")


def _use_temp_database() -> None:
    """Point the app at a throw-away database so evals never touch data/training.db."""
    os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/eval.db".replace("\\", "/")
    for f in (get_settings, dbs.get_engine, dbs.get_sessionmaker):
        f.cache_clear()


if __name__ == "__main__":
    _use_temp_database()
    raise SystemExit(main())
