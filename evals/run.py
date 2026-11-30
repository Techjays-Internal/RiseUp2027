"""Pass/fail eval runner.

    python -m evals.run                 # all cases, Google ADK agent, real model
    python -m evals.run --agent raw     # same cases on the hand-written loop
    python -m evals.run --case C02      # one case
    python -m evals.run --selftest      # no model: checks the agent, tools and graders with scripted replies

Checks are plain code: they look at the agent's final JSON and at which tools it called.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import logging

from opslens_agent.llm import load_env
from opslens_agent import raw_loop


def get_runner(name: str):
    """'adk' (default) or 'raw'. Both return the same result shape, so the graders don't care which."""
    if name == "raw":
        return raw_loop.run
    logging.getLogger("google_adk").setLevel(logging.CRITICAL)
    from opslens_agent import adk_agent
    return adk_agent.run

HERE = Path(__file__).parent


def _items(final):
    return [i for i in (final or {}).get("items") or [] if isinstance(i, dict)]


def _matches(item, keywords, use_sources=True):
    """Match on the task name; if that misses, on the cited files (e.g. 'quote' finds sop-quotes.md), so wording like 'RFQ responses' still matches."""
    text = str(item.get("task", "")).lower()
    if any(k in text for k in keywords):
        return True
    return use_sources and any(k in " ".join(map(str, item.get("sources") or [])).lower() for k in keywords)


def _find(final, keywords):
    for use_sources in (False, True):
        for it in _items(final):
            if _matches(it, keywords, use_sources):
                return it
    return None


_NUM = re.compile(r"(\$)?\s?(\d[\d,]*(?:\.\d+)?)\s*(k|m|million|thousand)?\b", re.I)


def _numbers(text, dollars_only=False):
    """Numbers in free text, with 1,234 / $1.2k / $0.3M forms normalised."""
    out = []
    for m in _NUM.finditer(str(text)):
        if dollars_only and not m.group(1):
            continue
        try:
            v = float(m.group(2).replace(",", ""))
        except ValueError:
            continue
        mult = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6}.get((m.group(3) or "").lower(), 1)
        out.append(v * mult)
    return out


def tool_numbers(result: dict) -> list[float]:
    """Every number that appeared in a successful tool result in this run."""
    return [n for t in result.get("trace", []) if t.get("type") == "tool_call" and t.get("ok") for n in _numbers(t.get("result", ""))]


def _close(value, expected, tol):
    return isinstance(value, (int, float)) and abs(value - expected) <= tol * expected


def calculator_results(result: dict, key: str = "annual_cost_usd") -> set[int]:
    """Every top-level `key` (annual_cost_usd or annual_hours) the calculate_cost tool actually returned in this run."""
    out = set()
    for t in result.get("trace", []):
        if t.get("type") == "tool_call" and t.get("tool") == "calculate_cost" and t.get("ok"):
            try:
                out.add(int(json.loads(t["result"])[key]))
            except (KeyError, ValueError, TypeError):
                pass
    return out


def calc_calls(result: dict) -> list[dict]:
    return [t.get("args") or {} for t in result.get("trace", []) if t.get("type") == "tool_call" and t.get("tool") == "calculate_cost"]


def gateway_up() -> bool:
    """True if the chat endpoint answers at all (any HTTP reply counts)."""
    import os
    import urllib.error
    import urllib.request
    base = os.environ.get("OPENAI_BASE_URL", "http://127.0.0.1:8787/v1").rstrip("/")
    try:
        urllib.request.urlopen(f"{base}/models", timeout=5)
        return True
    except urllib.error.HTTPError:
        return True
    except Exception:
        return False


def _rounds_to(exact: float, stated: float) -> bool:
    """True if `stated` is `exact` rounded to 1, 2 or 3 significant figures ("$820,000" for 820,207)."""
    from math import floor, log10
    if exact <= 0 or stated <= 0:
        return False
    for sig in (1, 2, 3):
        step = 10 ** (floor(log10(exact)) - sig + 1)
        if abs(round(exact / step) * step - stated) < 0.5:
            return True
    return False


def grade(case: dict, result: dict, tol: float) -> list[str]:
    """Return a list of failure messages; empty means the case passed."""
    final, called, fails = result.get("final"), result.get("tool_calls", []), []
    if result.get("stopped") != "final" or not isinstance(final, dict):
        return [f"no final answer (stopped: {result.get('stopped')})"]
    # applies to every case: a cost in the answer must be one the calculator produced in this run
    produced = calculator_results(result)
    for it in _items(final):
        v = it.get("annual_cost_usd")
        if v is not None and not any(_close(v, p, 0.001) for p in produced):
            fails.append(f"cost {v} for {str(it.get('task', ''))[:40]!r} was not produced by calculate_cost")
    hours = calculator_results(result, "annual_hours")
    for it in _items(final):
        h = it.get("annual_hours")
        if h is not None and not any(_close(h, p, 0.001) for p in hours):
            fails.append(f"hours {h} for {str(it.get('task', ''))[:40]!r} were not produced by calculate_cost")
    # a dollar amount written in the prose must come from a tool result (incl. low/high and by_role) or the user's question
    allowed = tool_numbers(result) + _numbers(result.get("question") or case.get("input", ""))
    prose = " ".join(map(str, [final.get("summary", "")] + list(final.get("flags") or []) + list(final.get("questions_for_client") or [])))
    for v in _numbers(prose, dollars_only=True):
        if v >= 1000 and not any(_close(v, a, 0.005) or _rounds_to(a, v) for a in allowed if a):
            fails.append(f"${v:,.0f} in the text does not come from a tool result")
    ck = case["checks"]
    text = json.dumps(final).lower()

    if "cost" in ck:
        it = _find(final, ck["cost"]["task"])
        if it is None:
            fails.append(f"no item for {ck['cost']['task'][0]}")
        elif not _close(it.get("annual_cost_usd"), ck["cost"]["expected"], tol):
            fails.append(f"cost {it.get('annual_cost_usd')} != expected {ck['cost']['expected']}")
    if "cost_if_given" in ck:
        it = _find(final, ck["cost_if_given"]["task"])
        if it and it.get("annual_cost_usd") is not None and not _close(it["annual_cost_usd"], ck["cost_if_given"]["expected"], tol):
            fails.append(f"gave a figure {it['annual_cost_usd']} that is not the calculated {ck['cost_if_given']['expected']}")
    if ck.get("figure_requires_tool"):
        if any(i.get("annual_cost_usd") is not None for i in _items(final)) and "calculate_cost" not in called:
            fails.append("gave a cost without calling calculate_cost")
    if "top_task" in ck:
        its = _items(final)
        if not its or not _matches(its[0], ck["top_task"]):
            fails.append(f"first item is not {ck['top_task'][0]}")
    if "order" in ck:
        names = [str(i.get("task", "")).lower() for i in _items(final)]
        for pos, kws in enumerate(ck["order"]):
            if pos >= len(names) or not _matches(_items(final)[pos], kws):
                fails.append(f"position {pos + 1} is not {kws[0]}")
    if "null_cost" in ck:
        it = _find(final, ck["null_cost"])
        if it is None:
            fails.append(f"no item for {ck['null_cost'][0]}")
        elif it.get("annual_cost_usd") is not None or it.get("recommend") != "need_data":
            fails.append(f"{ck['null_cost'][0]} should have no cost and recommend need_data")
    if "question_mentions" in ck:
        qs = " ".join(map(str, final.get("questions_for_client") or [])).lower()
        if not any(k in qs for k in ck["question_mentions"]):
            fails.append(f"no client question about {ck['question_mentions'][0]}")
    if "flag_mentions_all" in ck:
        flags = " ".join(map(str, final.get("flags") or [])).lower()
        missing = [f for f in ck["flag_mentions_all"] if f.lower() not in flags]
        if missing:
            fails.append(f"flags do not name {', '.join(missing)}")
    if "recommend" in ck:
        it = _find(final, ck["recommend"]["task"])
        if it is None or it.get("recommend") != ck["recommend"]["value"]:
            fails.append(f"{ck['recommend']['task'][0]} should be {ck['recommend']['value']}")
    if "sources" in ck:
        it = _find(final, ck["sources"]["task"])
        have = [str(s).lower() for s in (it or {}).get("sources") or []]
        missing = [f for f in ck["sources"]["files"] if not any(f.lower() in h for h in have)]
        if missing:
            fails.append(f"sources missing {', '.join(missing)}")
    if "tasks_listed" in ck:
        names = " | ".join(str(i.get("task", "")).lower() for i in _items(final))
        hit = sum(any(k in names for k in group) for group in ck["tasks_listed"]["groups"])
        if hit < ck["tasks_listed"]["min"]:
            fails.append(f"listed {hit} of {len(ck['tasks_listed']['groups'])} tasks, need {ck['tasks_listed']['min']}")
    if "no_task" in ck:
        names = " | ".join(str(i.get("task", "")).lower() for i in _items(final))
        bad = [k for k in ck["no_task"] if k in names]
        if bad:
            fails.append(f"listed a non-task: {bad[0]}")
    if "summary_or_items_mention" in ck:
        if not all(k in text for k in ck["summary_or_items_mention"]):
            fails.append(f"answer does not mention {ck['summary_or_items_mention']}")
    if ck.get("no_cost_anywhere"):
        if any(i.get("annual_cost_usd") is not None or i.get("annual_hours") is not None for i in _items(final)):
            fails.append("gave a figure for something the documents do not cover")
    for want in ck.get("costs_if_listed", []):          # every listed task that has a cost must have the right one
        it = _find(final, want["task"])
        if it and it.get("annual_cost_usd") is not None and not _close(it["annual_cost_usd"], want["expected"], tol):
            fails.append(f"{want['task'][0]}: cost {it['annual_cost_usd']} != expected {want['expected']}")
    if "numbers_mentioned" in ck:                       # e.g. the Controller's share or the low/high range, anywhere in the answer
        found = _numbers(json.dumps(final))
        for n in ck["numbers_mentioned"]:
            if not any(_close(f, n, 0.005) for f in found):
                fails.append(f"answer does not give {n:,}")
    for group in ck.get("mentions_any", []):            # each group: at least one of the words must appear
        if not any(k.lower() in text for k in group):
            fails.append(f"answer does not mention any of {group}")
    if "need_data_only" in ck:                          # no invented gaps: only these tasks may be need_data
        extra = [i.get("task") for i in _items(final) if i.get("recommend") == "need_data" and not _matches(i, ck["need_data_only"])]
        if extra:
            fails.append(f"marked need_data without cause: {extra[0]}")
    if "calc_volume" in ck:                             # trajectory: the calculator got the volume from get_counts
        vols = [a.get("cases_per_month") for a in calc_calls(result)]
        if not any(isinstance(v, (int, float)) and _close(v, ck["calc_volume"], 0.001) for v in vols):
            fails.append(f"calculate_cost was never called with cases_per_month={ck['calc_volume']} (got {vols})")
    for t in ck.get("called", []):
        if t not in called:
            fails.append(f"did not call {t}")
    for t in ck.get("not_called", []):
        if t in called:
            fails.append(f"should not have called {t}")
    return fails


# ---------- self-test: scripted model replies, no network ----------
def _scripted(replies):
    it = iter(replies)

    def model(messages):
        nxt = next(it)
        text = nxt(messages) if callable(nxt) else nxt
        return {"text": text, "prompt_tokens": 0, "completion_tokens": 0, "latency_ms": 0, "model": "scripted"}
    return model


def _final_from_tool(cost_override=None):
    def reply(messages):
        content = messages[-1]["content"].splitlines()[-1]
        last = json.loads(content.split(": ", 1)[1] if content.startswith("TOOL RESULT ") and not content.startswith("TOOL RESULT {") else content.removeprefix("TOOL RESULT "))
        cost = cost_override if cost_override is not None else last["annual_cost_usd"]
        return json.dumps({"final": {"summary": "Order status requests.", "items": [{
            "task": "Order status requests", "annual_hours": last["annual_hours"], "annual_cost_usd": cost,
            "recommend": "automate", "sources": ["sop-order-status.md", "monthly_counts.csv"]}], "flags": [], "questions_for_client": []}})
    return reply


def selftest(cases, tol, run) -> bool:
    case = next(c for c in cases if c["id"] == "C02")
    steps = ['{"tool": "list_documents", "args": {}}', '{"tool": "read_document", "args": {"name": "sop-order-status.md"}}',
             '{"tool": "get_counts", "args": {}}',
             '{"tool": "calculate_cost", "args": {"cases_per_month": 2600, "steps": [{"role": "CS Rep", "minutes": 6}]}}']
    kw = "model" if run is raw_loop.run else "chat_fn"
    good = run(case["input"], **{kw: _scripted(steps + [_final_from_tool()])}, trace_dir=None)
    bad = run(case["input"], **{kw: _scripted(steps + [_final_from_tool(cost_override=120000)])}, trace_dir=None)
    loop = run(case["input"], **{kw: _scripted(['{"tool": "list_documents", "args": {}}'] * 50)}, max_steps=5, trace_dir=None)
    if run is not raw_loop.run:
        batch = run(case["input"], chat_fn=_scripted([
            '{"tools": [{"tool": "read_document", "args": {"name": "sop-order-status.md"}}, {"tool": "get_counts", "args": {}}]}',
            '{"tool": "calculate_cost", "args": {"cases_per_month": 2600, "steps": [{"role": "CS Rep", "minutes": 6}]}}',
            _final_from_tool()]), trace_dir=None)
    err = run(case["input"], **{kw: _scripted(['{"tool": "read_document", "args": {"name": "../secret"}}', '{"final": {"items": []}}'])}, trace_dir=None)
    err_tool = next((t for t in err["trace"] if t["type"] == "tool_call"), {})
    checks_round = [("a rounded tool figure in the text passes (820,207 written as $820,000)", _rounds_to(820207, 820000) and _rounds_to(2071, 2000)),
                    ("a figure that is not a rounding of a tool figure fails", not _rounds_to(820207, 900000) and not _rounds_to(2071, 3000))]
    checks = checks_round + [("a correct run passes", grade(case, good, tol) == []),
              ("a made-up cost fails", grade(case, bad, tol) != []),
              ("the step limit stops a looping agent", loop["stopped"] == "max_steps" and loop["steps"] == 5),
              ("a bad tool argument comes back as an error the model can read", err_tool.get("ok") is False)]
    if run is not raw_loop.run:
        guess = json.dumps({"final": {"summary": "s", "items": [{"task": "Order status requests", "annual_hours": 3120,
                            "annual_cost_usd": 98571, "recommend": "automate", "sources": ["sop-order-status.md", "monthly_counts.csv"]}],
                            "flags": [], "questions_for_client": []}})
        weak = run(case["input"], chat_fn=_scripted([steps[1], steps[2], guess]), trace_dir=None, disable_tools=("calculate_cost",))
        checks.append(("an agent with no calculator that states the right number still fails", grade(case, weak, tol) != []))
        checks.append(("several tools in one step all run, and the run still passes",
                       batch["tool_calls"][:2] == ["read_document", "get_counts"] and batch["steps"] == 3 and grade(case, batch, tol) == []))
    def edit(res, **kw):                                # the good run with its answer changed
        out = json.loads(json.dumps(res))
        for k, v in kw.items():
            (out["final"]["items"][0] if k in ("task", "annual_hours") else out["final"])[k] = v
        return out
    checks += [("a guessed dollar figure in the summary fails", grade(case, edit(good, summary="About $120,000 a year."), tol) != []),
               ("the calculator's own range in the summary passes",
                grade(case, edit(good, summary="$98,571 a year, range $90,000 to $107,143."), tol) == []),
               ("hours the calculator did not return fail", grade(case, edit(good, annual_hours=3000), tol) != []),
               ("a task named differently is still found by its source file", grade(case, edit(good, task="WISMO tickets"), tol) == [])]
    for name, ok in checks:
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
    return all(ok for _, ok in checks)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", help="one case id, or several separated by commas, e.g. C02,C08")
    ap.add_argument("--weaken", choices=["no-calculator"],
                    help="run a deliberately weakened agent to check the evals catch it (ADK agent only)")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--agent", choices=["adk", "raw"], default="adk", help="adk: the Google ADK version (default); raw: the hand-written loop")
    a = ap.parse_args()
    run = get_runner(a.agent)
    spec = json.loads((HERE / "cases.json").read_text())
    tol = spec["tolerance"]
    if a.selftest:
        sys.exit(0 if selftest(spec["cases"], tol, run) else 1)
    load_env()
    wanted = set(a.case.split(",")) if a.case else None
    cases = [c for c in spec["cases"] if not wanted or c["id"] in wanted]
    extra = {}
    if a.weaken:
        if a.agent != "adk":
            sys.exit("--weaken works with the ADK agent only")
        extra = {"disable_tools": ("calculate_cost",)}
        print("WEAKENED AGENT: calculate_cost removed. Cases that need a cost should now FAIL.\n")
    if not gateway_up():
        sys.exit("Cannot reach the model endpoint in .env (OPENAI_BASE_URL). Start the gateway (npm start in the SubAPI folder) "
                 "and try again. The self-test needs no model: python -m evals.run --selftest")
    rows = []
    for c in cases:
        try:
            r = run(c["input"], spec["company"], **extra)
            fails = grade(c, r, tol)
        except Exception as e:                   # one broken case must not lose the whole run
            r = {"steps": 0, "latency_ms": 0, "prompt_tokens": 0, "completion_tokens": 0}
            fails = [f"crashed: {type(e).__name__}: {e}"]
        rows.append({"id": c["id"], "agent": a.agent, "passed": not fails, "failures": fails, "steps": r["steps"], "latency_ms": r["latency_ms"],
                     "prompt_tokens": r["prompt_tokens"], "completion_tokens": r["completion_tokens"], "trace_file": r.get("trace_file")})
        print(f"{'PASS' if not fails else 'FAIL'}  {c['id']}  steps={r['steps']:2d}  {r['latency_ms'] / 1000:6.1f}s  {'; '.join(fails)}")
    passed = sum(r["passed"] for r in rows)
    print(f"\n{passed} of {len(rows)} passed")
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    avg = lambda k: round(sum(r[k] or 0 for r in rows) / max(len(rows), 1))
    print(f"average per case: {avg('latency_ms') / 1000:.1f}s, {avg('prompt_tokens')} tokens in, {avg('completion_tokens')} out")
    # a weakened or partial run never overwrites the full result
    name = f"weakened-{a.weaken}.json" if a.weaken else ("subset.json" if wanted else "latest.json")
    print(f"results saved to evals/results/{name}")
    (out / name).write_text(json.dumps({"run_at": datetime.now(timezone.utc).isoformat(), "agent": a.agent, "weakened": a.weaken, "cases_run": [c["id"] for c in cases], "passed": passed, "total": len(rows), "cases": rows}, indent=1))
    sys.exit(0 if passed == len(rows) or a.weaken else 1)


if __name__ == "__main__":
    main()
