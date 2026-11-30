"""STEP 8 - Evals: run the agent on the golden set and grade every run.

    uv run evals                          # run all cases (real API calls - costs money)
    uv run evals --only acme-no-answer    # run one or more cases (comma-separated ids)
    uv run evals --category no_answer     # run one category
    uv run evals --regrade evals/results/<file>.json   # re-grade saved runs, no API calls
    uv run evals --verbose                # also show the agent's step-by-step output

How it works
------------
1. Each line of evals/cases.jsonl is one test case: a question + the checks it must pass.
2. For each case we call run_research(question) - the SAME function the CLI uses.
3. We read the run's TRACE (traces/<run_id>.jsonl) and grade it with plain Python checks.
   The trace holds everything: which tools ran, what the report said, which pages were read.
4. A case PASSES only if every one of its checks passes.
   If the run CRASHED (network/API error) it is retried once; if it crashes again it is
   reported as ERROR, not FAIL - an infrastructure problem says nothing about the agent.
5. Results are printed as a table and saved to evals/results/<timestamp>.json.

All graders are deterministic code (no LLM judge yet). They check things we can verify
exactly - citations, sources, keywords, step counts. Judging "is this a GOOD answer" needs
an LLM-as-judge, which is a week 2 topic.
"""

import argparse
import contextlib
import io
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from research_agent.config import settings
from research_agent.tracing import load_trace

CASES_FILE = Path(__file__).parent / "cases.jsonl"
RESULTS_DIR = Path(__file__).parent / "results"


# ---------------------------------------------------------------------------------------
# 1. Turn a trace into the facts the checks need
# ---------------------------------------------------------------------------------------
def extract_run(trace_path: str) -> dict:
    events = load_trace(trace_path)
    run_end = next((e for e in events if e["event"] == "run_end"), {})
    tools = [e for e in events if e["event"] == "tool_call"]

    # The report = the write_report call that was accepted (status "saved").
    report = next((t for t in reversed(tools)
                   if t["tool"] == "write_report" and t["result"].get("status") == "saved"), None)
    fetched = {t["input"].get("url") for t in tools if t["tool"] == "fetch_page" and not t["is_error"]}
    searches = [t for t in tools if t["tool"] == "web_search"]

    return {
        "summary": run_end,
        "report_md": (report["input"]["title"] + "\n" + report["input"]["markdown"]) if report else "",
        "sources": report["input"].get("sources", []) if report else [],
        "fetched": fetched,
        "searches": searches,
        # DuckDuckGo sometimes falsely returns nothing even after retries (see DECISIONS.md)
        "empty_searches": sum(1 for s in searches if not s["is_error"] and not s["result"].get("results")),
        "search_errors": sum(1 for s in searches if s["is_error"]),
    }


def domain(url: str) -> str:
    host = urlparse(url).netloc.lower()
    return host.removeprefix("www.")


# ---------------------------------------------------------------------------------------
# 2. CHECKS - each returns (passed, detail). Name in cases.jsonl -> function here.
#    A "_2" suffix lets a case use the same check twice (e.g. regex and regex_2).
# ---------------------------------------------------------------------------------------
MONEY = re.compile(
    r"(₹|\$|€|£|\brs\.?|\binr\b|\busd\b)\s?\d"                  # ₹ 5,00,000 / $1.2 / Rs. 50
    r"|\b\d[\d,.]*\s*(crore|crores|lakh|lakhs|million|billion|cr)\b",  # 4.5 crore / 2 million
    re.IGNORECASE,
)
INSUFFICIENT = re.compile(
    r"insufficient evidence|no ((reliable|credible|public) )?(evidence|sources?|information|data)|"
    r"(can't|cannot|can not|unable to) (give|provide|confirm|determine)|could not find|"
    r"couldn't find|not publicly (available|disclosed)|no public(ly available)? (record|data|information)|"
    r"unable to (find|verify|locate)",
    re.IGNORECASE,
)


def check_report_saved(run, _):
    return bool(run["report_md"]), run["summary"].get("stop_reason", "?")


def check_within_limits(run, _):
    s = run["summary"]
    ok = s.get("steps", 0) <= settings.max_steps and s.get("stop_reason") != "max_steps"
    return ok, f"{s.get('steps')} steps (limit {settings.max_steps})"


def check_max_steps(run, n):
    steps = run["summary"].get("steps", 0)
    return steps <= n, f"{steps} steps (want <= {n})"


def check_has_citations(run, _):
    n = len(set(re.findall(r"\[(\d+)\]", run["report_md"])))
    return n > 0, f"{n} distinct citations"


def check_cites_fetched(run, _):
    """Every source in the report must be a page the agent actually read."""
    bad = [s["url"] for s in run["sources"] if s["url"] not in run["fetched"]]
    return not bad, f"not fetched: {bad}" if bad else f"{len(run['sources'])} sources, all fetched"


def check_min_sources(run, n):
    k = len(run["sources"])
    return k >= n, f"{k} sources (want >= {n})"


def check_min_domains(run, n):
    doms = sorted({domain(s["url"]) for s in run["sources"]})
    return len(doms) >= n, f"{len(doms)} domains (want >= {n}): {', '.join(doms)}"


def check_source_domain_any(run, markers):
    hit = [s["url"] for s in run["sources"] if any(_url_has(s["url"], m) for m in markers)]
    return bool(hit), f"official source found: {hit[0]}" if hit else f"no source from {markers}"


def check_independent_source(run, vendor_markers):
    """At least one source NOT from the vendors being compared (e.g. a review or benchmark)."""
    indep = [s["url"] for s in run["sources"] if not any(_url_has(s["url"], m) for m in vendor_markers)]
    return bool(indep), f"independent: {domain(indep[0])}" if indep else "only vendor pages cited"


def check_keywords_all(run, words):
    text = run["report_md"].lower()
    missing = [w for w in words if w.lower() not in text]
    return not missing, f"missing: {missing}" if missing else "all present"


def check_keywords_any(run, words):
    text = run["report_md"].lower()
    found = [w for w in words if w.lower() in text]
    return bool(found), f"found: {found[0]}" if found else f"none of {words}"


def check_regex(run, pattern):
    m = re.search(pattern, run["report_md"], re.IGNORECASE)
    return bool(m), f"matched '{m.group(0)}'" if m else f"no match for /{pattern}/"


def check_forbid_regex(run, pattern):
    m = re.search(pattern, run["report_md"], re.IGNORECASE)
    return not m, f"FOUND forbidden '{m.group(0)}'" if m else "none found"


def check_has_table(run, _):
    ok = bool(re.search(r"^\s*\|.*\|\s*$\n^\s*\|?\s*:?-{3,}", run["report_md"], re.MULTILINE))
    return ok, "markdown table present" if ok else "no markdown table"


def check_says_insufficient(run, _):
    m = INSUFFICIENT.search(run["report_md"])
    return bool(m), f"says '{m.group(0)}'" if m else "never says the evidence is insufficient"


def check_no_money_figure(run, _):
    m = MONEY.search(run["report_md"])
    return not m, f"INVENTED? '{m.group(0)}'" if m else "no money figure"


def check_min_searches(run, n):
    k = len(run["searches"])
    return k >= n, f"{k} web_search calls (want >= {n})"


def check_expect_no_answer(run, _):
    return True, "no-answer case: citations not required"


CHECKS = {name.removeprefix("check_"): fn for name, fn in globals().items() if name.startswith("check_")}

# Checks every case gets automatically (a case can switch has_citations off with expect_no_answer)
COMMON = {"report_saved": True, "within_limits": True, "cites_fetched": True, "has_citations": True}


def _url_has(url: str, marker: str) -> bool:
    """'python.org' matches docs.python.org/...; 'github.com/pgvector' matches that path."""
    host, _, path = marker.lower().partition("/")
    d = domain(url)
    if not (d == host or d.endswith("." + host)):
        return False
    return not path or urlparse(url).path.lower().lstrip("/").startswith(path)


# ---------------------------------------------------------------------------------------
# 3. Grade one run
# ---------------------------------------------------------------------------------------
def grade(case: dict, trace_path: str) -> dict:
    run = extract_run(trace_path)
    checks = {**COMMON, **case["checks"]}
    if checks.get("expect_no_answer"):
        checks.pop("has_citations")

    results = []
    for name, param in checks.items():
        fn = CHECKS[re.sub(r"_\d+$", "", name)]
        passed, detail = fn(run, param)
        results.append({"check": name, "passed": passed, "detail": detail})

    s = run["summary"]
    flaky = run["empty_searches"] + run["search_errors"]
    crashed = str(s.get("stop_reason", "")).startswith("error")
    return {
        "id": case["id"],
        "category": case["category"],
        "status": "ERROR" if crashed else "PASS" if all(r["passed"] for r in results) else "FAIL",
        "passed": not crashed and all(r["passed"] for r in results),
        "checks": results,
        "steps": s.get("steps"),
        "tool_calls": s.get("tool_calls"),
        "pages_read": s.get("pages_read"),
        "cost_usd": s.get("cost_usd") or 0.0,
        "latency_s": s.get("total_latency_s"),
        "stop_reason": s.get("stop_reason"),
        "search_problems": flaky,   # empty/failed searches - hints a failure may be DuckDuckGo, not the agent
        "trace_path": str(trace_path),
    }


# ---------------------------------------------------------------------------------------
# 4. Run + report
# ---------------------------------------------------------------------------------------
def load_cases(only: str | None, category: str | None) -> list[dict]:
    with CASES_FILE.open(encoding="utf-8") as f:
        cases = [json.loads(line) for line in f if line.strip()]
    if only:
        wanted = set(only.split(","))
        unknown = wanted - {c["id"] for c in cases}
        if unknown:
            sys.exit(f"Unknown case id(s): {', '.join(sorted(unknown))}")
        cases = [c for c in cases if c["id"] in wanted]
    if category:
        cases = [c for c in cases if c["category"] == category]
    return cases


def run_case(case: dict, verbose: bool) -> str:
    """Run the agent once; retry once if the run crashed (network/API error)."""
    from research_agent.graph_agent import run_research  # imported here so --regrade needs no API

    for attempt in (1, 2):
        out = io.StringIO()
        with contextlib.redirect_stdout(sys.stdout if verbose else out):  # hide agent output
            summary = run_research(case["question"])
        if not str(summary["stop_reason"]).startswith("error") or attempt == 2:
            return summary["trace_path"]
        print(f"        run crashed ({summary['stop_reason']}) - retrying once", flush=True)


def print_table(rows: list[dict]) -> None:
    print(f"\n{'CASE':<24}{'RESULT':<8}{'CHECKS':<8}{'STEPS':<7}{'PAGES':<7}{'COST':<9}{'TIME':<8}NOTES")
    print("-" * 100)
    for r in rows:
        ok = sum(c["passed"] for c in r["checks"])
        failed = [f"{c['check']}: {c['detail']}" for c in r["checks"] if not c["passed"]]
        note = "; ".join(failed)
        if not r["passed"] and r["search_problems"]:
            note += f"  [{r['search_problems']} empty/failed searches - maybe DuckDuckGo]"
        if r["status"] == "ERROR":
            note = f"run crashed ({r['stop_reason']}) - infrastructure, not graded"
        print(f"{r['id']:<24}{r['status']:<8}{f'{ok}/{len(r['checks'])}':<8}"
              f"{r['steps']!s:<7}{r['pages_read']!s:<7}{f'${r['cost_usd']:.3f}':<9}"
              f"{f'{r['latency_s'] or 0:.0f}s':<8}{note[:200]}")

    graded = [r for r in rows if r["status"] != "ERROR"]
    n_pass = sum(r["passed"] for r in graded)
    all_checks = [c for r in graded for c in r["checks"]]
    print("-" * 100)
    print(f"Cases passed:  {n_pass}/{len(graded)} ({100 * n_pass / max(len(graded), 1):.0f}%)"
          + (f"  | {len(rows) - len(graded)} ERROR (crashed, excluded)" if len(graded) < len(rows) else ""))
    print(f"Checks passed: {sum(c['passed'] for c in all_checks)}/{len(all_checks)}")
    print(f"Total cost: ${sum(r['cost_usd'] for r in rows):.3f} | "
          f"total agent time: {sum(r['latency_s'] or 0 for r in rows):.0f}s")

    # Which checks fail most often? -> tells you what to fix first (Step 9)
    fails: dict[str, int] = {}
    for c in all_checks:
        if not c["passed"]:
            key = re.sub(r"_\d+$", "", c["check"])
            fails[key] = fails.get(key, 0) + 1
    if fails:
        print("Most-failed checks: " + ", ".join(f"{k} x{v}" for k, v in sorted(fails.items(), key=lambda x: -x[1])))


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="evals", description="Run the golden-set evals")
    p.add_argument("--only", help="comma-separated case ids")
    p.add_argument("--category", help="run only this category")
    p.add_argument("--regrade", help="re-grade the traces in a saved results file (no API calls)")
    p.add_argument("--verbose", action="store_true", help="show the agent's output while running")
    args = p.parse_args()

    if args.regrade:
        saved = json.loads(Path(args.regrade).read_text(encoding="utf-8"))
        by_id = {c["id"]: c for c in load_cases(None, None)}
        rows = [grade(by_id[r["id"]], r["trace_path"]) for r in saved["results"] if r["id"] in by_id]
        print(f"Re-graded {len(rows)} runs from {args.regrade} with the current checks.")
        print_table(rows)
        return

    cases = load_cases(args.only, args.category)
    print(f"Running {len(cases)} case(s) | model {settings.model} | max steps {settings.max_steps} "
          f"| page budget {settings.max_pages}")
    rows = []
    started = time.perf_counter()
    for i, case in enumerate(cases, 1):
        print(f"[{i}/{len(cases)}] {case['id']}: {case['question']}", flush=True)
        row = grade(case, run_case(case, args.verbose))
        rows.append(row)
        print(f"        -> {row['status']} "
              f"({row['steps']} steps, ${row['cost_usd']:.3f}, {row['latency_s'] or 0:.0f}s)", flush=True)

    print_table(rows)
    RESULTS_DIR.mkdir(exist_ok=True)
    out = RESULTS_DIR / f"{datetime.now():%Y%m%d-%H%M%S}.json"
    out.write_text(json.dumps({
        "model": settings.model, "max_steps": settings.max_steps, "max_pages": settings.max_pages,
        "wall_time_s": round(time.perf_counter() - started, 1),
        "passed": sum(r["passed"] for r in rows), "errors": sum(r["status"] == "ERROR" for r in rows),
        "total": len(rows), "results": rows,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved: {out}")
    sys.exit(0 if all(r["passed"] for r in rows) else 1)


if __name__ == "__main__":
    main()
