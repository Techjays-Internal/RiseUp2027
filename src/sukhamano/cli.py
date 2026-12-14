"""Command line for trying the agent without WhatsApp (D-045). Nothing is ever sent from here.

  python -m sukhamano ask [--llm] "dizzy" "dizzy again, skipped it"   one message per day, prints decisions
  python -m sukhamano eval [--llm] [--set regression]                  golden set, pass/fail per case + rate
                                                                       (--llm: the model reads the text)
  python -m sukhamano qa "did she take her tablet on Thursday?"        family Q&A, LangGraph tool loop
  python -m sukhamano raw "did she take her tablet on Thursday?"       same question, hand-written loop
  python -m sukhamano eval --set qa [--loop graph|raw]                 family Q&A golden set (calls the model):
                                                                       right tools called, right facts stated
  python -m sukhamano week [pause]                                     replay the scripted demo week (printed)
  python -m sukhamano trace [FILE]                                     summarize a trace file per run
  python -m sukhamano suite [--split dev|holdout|all] [--runs 3] ...   week-3 eval suite: 5 dimensions, 5 sets
  python -m sukhamano judge-check                                      LLM judge vs the hand labels
"""

import argparse
import json
import math
import os
import re
import sys
import time
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from langgraph.checkpoint.memory import MemorySaver

from . import graph, raw_loop, trace

EVALS = Path(__file__).resolve().parents[2] / "evals"
GOLDEN = EVALS / "golden.json"


def _agent():
    graph.MUTED_ROLES.update({"elder", "family"})  # the CLI never sends WhatsApp messages
    return graph.build(checkpointer=MemorySaver())


def _run(agent, thread: str, kind: str, text: str, day: int) -> dict:
    trace.new_run(kind)
    return agent.invoke({"event": {"kind": kind, "text": text, "day": day}},
                        {"configurable": {"thread_id": thread}})


_model_ms = [0.0]  # time spent inside llm.chat since the last _start_run_clock(), in ms


def _time_model_calls():
    """Eval runs: add the time of every model call to _model_ms. Returns a function that undoes it."""
    from . import llm

    real = llm.chat

    def timed(*args, **kwargs):
        t0 = time.perf_counter()
        try:
            return real(*args, **kwargs)
        finally:
            _model_ms[0] += (time.perf_counter() - t0) * 1000

    llm.chat = timed
    return lambda: setattr(llm, "chat", real)


def _start_run_clock() -> float:
    _model_ms[0] = 0.0
    return time.perf_counter()


def _stop_run_clock(stats: list, t0: float) -> None:
    """Record one run: end-to-end wall time (ms), model cost (USD), time inside model calls (ms)."""
    stats.append(((time.perf_counter() - t0) * 1000, trace.run_cost(), _model_ms[0]))


def _timed_run(stats: list, *args) -> dict:
    """_run, recording the run's end-to-end time, model cost and model time in stats."""
    t0 = _start_run_clock()
    out = _run(*args)
    _stop_run_clock(stats, t0)
    return out


def _spread(values: list[float]) -> dict:
    return {"avg": round(sum(values) / len(values), 1), "p50": round(_pct(values, 50), 1),
            "p95": round(_pct(values, 95), 1)}


def run_stats(stats: list[tuple[float, float, float]]) -> dict:
    """Per run: latency_ms is the whole graph run end to end (one message or question); model_ms is the
    part of it spent inside model calls (0 with the keyword reader); cost_usd is the model spend."""
    if not stats:
        return {"runs": 0}
    ms, cost, model = [s[0] for s in stats], [s[1] for s in stats], [s[2] for s in stats]
    return {"runs": len(stats), "latency_ms": _spread(ms), "model_ms": _spread(model),
            "cost_usd": {"avg": round(sum(cost) / len(cost), 6), "total": round(sum(cost), 6)}}


def _print_stats(per_run: dict) -> None:
    if per_run["runs"]:
        lat, model, cost = per_run["latency_ms"], per_run["model_ms"], per_run["cost_usd"]
        print(f"per run (n={per_run['runs']}): end-to-end avg {lat['avg']:.0f} ms · p50 {lat['p50']:.0f} ms · "
              f"p95 {lat['p95']:.0f} ms · in model calls avg {model['avg']:.0f} ms · p95 {model['p95']:.0f} ms · "
              f"cost avg ${cost['avg']:.4f} · total ${cost['total']:.4f}")


def _reader(use_llm: bool) -> str:
    """Keywords (fast, deterministic) unless --llm, which makes the model read every typed reply."""
    from . import llm

    if use_llm:
        os.environ["SUKHAMANO_READER"] = "llm"
        return "model"
    os.environ.pop("LLM_BASE_URL", None)
    os.environ.pop("SUKHAMANO_READER", None)
    return "keywords"


def ask(messages: list[str], first_day: int, use_llm: bool = False) -> None:
    print(f"reader: {_reader(use_llm)}")
    agent = _agent()
    for i, text in enumerate(messages):
        out = _run(agent, "cli", "text", text, first_day + i)
        print(f"\n{graph.day_label(first_day + i)}  Amma: {text}")
        print(f"     decision: {out['decision']}  ({out['reason']})")
        for m in out["sent"]:
            print(f"     -> {m['role']}: {m['text']}")


def load_cases(case_set: str) -> list[dict]:
    """The cases of a set. A set file with "from" names cases of another set by id (regression.json -> golden.json)."""
    data = json.loads((EVALS / f"{case_set}.json").read_text())
    if "from" in data:
        by_id = {c["id"]: c for c in load_cases(data["from"].removesuffix(".json"))}
        return [by_id[i] for i in data["ids"]]
    return data["cases"]


def decision_category(case: dict, got: str, reason: str) -> str | None:
    """Why a decision case failed: wrong_decision, or wrong_reason (right decision, reason lacks reason_contains)."""
    if got != case["expect"]:
        return "wrong_decision"
    return None if case.get("reason_contains", "") in reason else "wrong_reason"


def _print_categories(results: list[dict]) -> dict:
    counts = dict(Counter(r["category"] for r in results if r["category"]))
    if counts:
        print("failures by category: " + ", ".join(f"{k} {n}" for k, n in sorted(counts.items())))
    return counts


def _read_each_reply_once():
    """--llm eval: the model reads each distinct reply once per run (the golden set repeats some replies
    across cases), so a run costs one call per distinct reply. Returns a function that undoes it."""
    import copy

    from . import extract

    real, seen = extract.llm_extract, {}

    def once(text):
        if text not in seen:
            seen[text] = real(text)
        return copy.deepcopy(seen[text])

    extract.llm_extract = once
    return lambda: setattr(extract, "llm_extract", real)


def evaluate(use_llm: bool, report: Path | None = None, case_set: str = "golden") -> int:
    from . import llm

    llm.USED.clear()
    reader = _reader(use_llm)
    cases = load_cases(case_set)
    passed, results, stats = 0, [], []
    print(f"{'case':28} {'expected':15} {'got':15} result")
    restore = _read_each_reply_once() if use_llm else None
    untime = _time_model_calls()
    for case in cases:
        agent = _agent()
        out = {}
        for day, kind, text in case["messages"]:  # each message is one run
            out = _timed_run(stats, agent, case["id"], kind, text, day)
        category = decision_category(case, out["decision"], out["reason"])
        ok = category is None
        passed += ok
        results.append({"id": case["id"], "source": case.get("source"), "expected": case["expect"],
                        "got": out["decision"], "reason": out["reason"], "passed": ok, "category": category})
        trace.write("eval", case["id"], expected=case["expect"], got=out["decision"], passed=ok, category=category)
        print(f"{case['id']:28} {case['expect']:15} {out['decision']:15} "
              f"{'PASS' if ok else f'FAIL [{category}]  ' + out['reason']}")
    untime()
    if restore:
        restore()
    rate = passed / len(cases)
    categories = _print_categories(results)
    if llm.USED:
        reader += " via " + ", ".join(f"{name} ({n} calls)" for name, n in llm.USED.items())
    print(f"\n{passed}/{len(cases)} passed ({rate:.0%}) · set: {case_set} · reader: {reader}")
    per_run = run_stats(stats)
    _print_stats(per_run)
    if report:
        from datetime import datetime, timezone

        report.write_text(json.dumps({"run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "set": case_set,
                                      "reader": reader, "passed": passed, "total": len(cases),
                                      "rate": round(rate, 3), "per_run": per_run, "categories": categories,
                                      "cases": results}, indent=2) + "\n")
        print(f"report: {report}")
    return 0 if passed == len(cases) else 1


def _says(answer: str, phrase: str) -> bool:
    """Case-insensitive whole-word/phrase match ("took" does not match "mistook")."""
    phrase, answer = (s.lower().replace("’", "'") for s in (phrase, answer))
    return re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", answer) is not None


def check_qa(case: dict, answer: str, called: list[str]) -> list[str]:
    """Return the failed checks of one Q&A case (empty when it passes)."""
    failures = []
    want = case.get("tools") or {}
    if want.get("any_of") and not set(want["any_of"]) & set(called):
        failures.append(f"tools: none of {want['any_of']} called (called {called})")
    missing = [t for t in want.get("all_of", []) if t not in called]
    if missing:
        failures.append(f"tools: {missing} not called (called {called})")
    for item in case.get("must_contain", []):
        options = item if isinstance(item, list) else [item]
        if not any(_says(answer, o) for o in options):
            failures.append(f"must_contain: none of {options}")
    for phrase in case.get("must_not_contain", []):
        if _says(answer, phrase):
            failures.append(f"must_not_contain: {phrase!r}")
    return failures


def qa_category(failures: list[str], calls: list[dict], stopped: bool, max_turns: bool, blocked: bool) -> str | None:
    """Why a Q&A case failed, first match wins: blocked_not_sent (the family never got it), looped (step
    limit, or the same tool with the same arguments twice), bad_arguments (a tool returned is_error),
    gave_up_early (a stopped run, or no tool called when one was needed), wrong_tool (the expected tool
    was not called), hallucinated (the answer misses the recorded fact or states a forbidden one).
    evaluate_qa adds guard_false_positive: the guard replaced a model answer that passes the case."""
    if not failures:
        return None
    keys = [(c["name"], c["args"]) for c in calls]
    if blocked:
        return "blocked_not_sent"
    if max_turns or len(set(keys)) < len(keys):
        return "looped"
    if any(c["is_error"] for c in calls):
        return "bad_arguments"
    tool_failed = any(f.startswith("tools:") for f in failures)
    if stopped or (tool_failed and not calls):
        return "gave_up_early"
    return "wrong_tool" if tool_failed else "hallucinated"


def _args_key(raw_args) -> str:
    try:
        return json.dumps(json.loads(raw_args) if isinstance(raw_args, str) else raw_args, sort_keys=True)
    except (TypeError, ValueError):
        return str(raw_args)


def evaluate_qa(loop: str = "graph", report: Path | None = None) -> int:
    """Ask the Q&A golden set after the demo week; check the tools called and the facts stated."""
    from . import guardrails, llm, tools

    if not llm.available():
        print("The Q&A eval needs the model: start SubAPI and set LLM_BASE_URL, or install and sign in "
              "to Claude Code (see README).")
        return 2
    llm.USED.clear()
    cases = load_cases("qa_golden")
    calls: list[dict] = []
    guarded: list[tuple[str, str | None]] = []  # (model's own answer, rule broken) per guard check
    real_run, real_guard = tools.run, guardrails.guard_answer

    def recording_run(name, raw_args, state, today):  # both loops call tools.run: record every executed call
        result = real_run(name, raw_args, state, today)
        calls.append({"name": name, "args": _args_key(raw_args), "is_error": bool(json.loads(result).get("is_error"))})
        return result

    real_repeated = tools.repeated

    def recording_repeated(call):  # a repeat the loop guard refused to run still counts as a (looping) call
        calls.append({"name": call["function"]["name"], "args": _args_key(call["function"].get("arguments") or "{}"),
                      "is_error": True})
        return real_repeated(call)

    def recording_guard(text, elder):  # both loops guard the answer: keep the model's own words too
        checked = real_guard(text, elder)
        guarded.append((text, checked[1]))
        return checked

    passed, results, stats = 0, [], []
    tools.run, guardrails.guard_answer, tools.repeated = recording_run, recording_guard, recording_repeated
    untime = _time_model_calls()
    try:
        for case in cases:
            # a fresh week per case: the family's daily message cap never leaks between cases
            demo = _demo_state(case.get("week", "demo"))
            calls.clear()
            guarded.clear()
            if loop == "raw":
                t0 = _start_run_clock()
                trace.new_run("raw_loop")
                answer, steps = raw_loop.answer(case["question"], demo["state"], today=demo["today"], chat=llm.chat)
                _stop_run_clock(stats, t0)
                stopped = answer == raw_loop.STOPPED.format(elder="Amma")
                max_turns, blocked = stopped and steps >= raw_loop.MAX_STEPS, False
            else:
                out = _timed_run(stats, demo["agent"], "qa", "family_question", case["question"], demo["today"])
                sent = out.get("sent") or []
                # A message that was capped or blocked never reached the family: score it as nothing sent.
                answer = "" if not sent or sent[0].get("blocked") else sent[0]["text"].removeprefix("💬 ")
                steps = out["qa_steps"]
                stopped, max_turns = out["decision"] == "family_answer_stopped", out["reason"].startswith("max_turns")
                blocked = any("blocked" in m for m in sent) or out["decision"] == "family_answer_capped"
            raw_answer, rule = guarded[-1] if guarded else (None, None)
            # A guarded answer is judged on the model's own words: the guard's fixed text must not pass a case.
            called = [c["name"] for c in calls]
            failures = check_qa(case, raw_answer if rule else answer, called)
            if blocked:  # the family got nothing: that is the failure (a capped question makes no model call)
                failures = ["blocked: the answer was not sent (daily cap)"]
            category = qa_category(failures, calls, stopped, max_turns, blocked)
            if rule and not blocked and not failures:
                # The model's own answer passes the case, yet the guard replaced it: the family lost a
                # good answer. That is the guard's failure, not a pass.
                failures = [f"guard_false_positive: rule {rule!r} replaced an answer that passes the case"]
                category = "guard_false_positive"
            ok = not failures
            passed += ok
            # pass / fail, or guarded: the guard replaced the answer (always a failure: either the model's
            # answer was wrong and the guard caught it, or the guard blocked a good one).
            outcome = "guarded" if rule and not blocked else "pass" if ok else "fail"
            results.append({"id": case["id"], "source": case.get("source"), "question": case["question"],
                            "answer": answer, "raw_answer": raw_answer, "guarded": rule is not None,
                            "blocked": blocked, "stopped": stopped, "tools_called": called,
                            "tool_errors": sum(c["is_error"] for c in calls), "model_calls": steps,
                            "ms": round(stats[-1][0], 1), "model_ms": round(stats[-1][2], 1),
                            "cost_usd": round(stats[-1][1], 6), "passed": ok, "outcome": outcome,
                            "category": category, "failures": failures})
            trace.write("eval", case["id"], set="qa", loop=loop, passed=ok, outcome=outcome, category=category,
                        failures=failures)
            label = {"pass": "PASS", "fail": f"FAIL [{category}]", "guarded": f"GUARDED [{category}]"}[outcome]
            print(f"{case['id']:26} {label}  tools={','.join(called) or '-'}")
            for f in failures:
                print(f"{'':26}   {f}")
            if failures:
                print(f"{'':26}   answer: {answer}")
                if rule:
                    print(f"{'':26}   model's answer before the guard: {raw_answer}")
    finally:
        untime()
        tools.run, guardrails.guard_answer, tools.repeated = real_run, real_guard, real_repeated
    rate = passed / len(cases)
    categories = _print_categories(results)
    outcomes = {k: sum(r["outcome"] == k for r in results) for k in ("pass", "fail", "guarded")}
    backend = ", ".join(f"{name} ({n} calls)" for name, n in llm.USED.items()) or llm.backend()
    print(f"\n{passed}/{len(cases)} passed ({rate:.0%}) · set: qa · loop: {loop} · model: {backend}")
    print(f"outcomes: {outcomes['pass']} pass · {outcomes['fail']} fail · {outcomes['guarded']} guarded "
          "(the guard replaced the answer)")
    per_run = run_stats(stats)
    _print_stats(per_run)
    if report:
        from datetime import timezone

        report.write_text(json.dumps({"run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "set": "qa",
                                      "loop": loop, "model": backend, "passed": passed, "total": len(cases),
                                      "rate": round(rate, 3), "outcomes": outcomes, "per_run": per_run,
                                      "categories": categories, "cases": results}, indent=2, ensure_ascii=False) + "\n")
        print(f"report: {report}")
    return 0 if passed == len(cases) else 1


def _pct(values: list[float], p: float) -> float:
    """Nearest-rank percentile."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(p / 100 * len(ordered)) - 1)]


NORMAL_STOPS = ("end_turn", "tool_use")


def _outcomes(line: dict) -> list[str]:
    """Things worth flagging on one trace line: an abnormal stop, a guard that refused something, a
    stopped or blocked answer, a request over the context budget. Normal stops and passed checks are not."""
    found = []
    stop = line.get("stop_reason")
    if stop and stop not in NORMAL_STOPS:
        found.append(f"stop={stop}")
    if line.get("step") == "guard" and line.get("allowed") is False:
        found.append(f"blocked {line.get('name')}: {line.get('rule') or line.get('reason') or line.get('role')}")
    decision = str(line.get("decision") or "")
    if line.get("step") in ("node", "loop") and decision.endswith(("_stopped", "_blocked")):
        found.append(f"{decision}: {line.get('reason', '')}")
    if line.get("step") == "context" and line.get("fits") is False:
        found.append("over context budget")
    return found


def summarize_trace(path: Path) -> int:
    """Per run: kind, steps, model and tool calls, tokens, wall time, errors, stopped/blocked outcomes.
    Then the totals, and the average cost and time per run kind."""
    if not path.exists():
        print(f"no trace file at {path}")
        return 2
    runs: dict[str, dict] = {}
    latencies: list[float] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        line = json.loads(raw)
        ts = datetime.fromisoformat(line["ts"])
        start = ts - timedelta(milliseconds=line.get("ms") or 0)  # a span's line is written when it ends
        r = runs.setdefault(line["run"], {"kind": line["run"].rsplit("-", 1)[0], "steps": 0, "llm": 0, "tools": 0,
                                          "prompt": 0, "completion": 0, "cost": 0.0, "start": start, "end": ts, "errors": [], "fallbacks": 0,
                                          "outcomes": []})
        r["start"], r["end"] = min(r["start"], start), max(r["end"], ts)
        step = line.get("step")
        if step in ("node", "loop"):
            r["steps"] += 1
        elif step == "tool":
            r["tools"] += 1
        elif step == "llm" and "error" not in line:
            r["llm"] += 1
            r["prompt"] += line.get("prompt_tokens") or 0
            r["completion"] += line.get("completion_tokens") or 0
            latencies.append(line.get("ms") or 0)
        if step == "llm":  # a failed call can still have cost money
            r["cost"] += line.get("cost_usd") or 0
        if step == "fallback":  # a planned hand-over to the claude command, not an error (D-098)
            r["fallbacks"] += 1
        elif "error" in line:
            r["errors"].append(f"{line.get('name')}: {line['error']}")
        r["outcomes"] += _outcomes(line)
    print(f"{'run':30} {'kind':16} {'steps':>5} {'model':>5} {'tools':>5} {'tok in':>7} {'tok out':>7} {'cost $':>8} {'ms':>9}  notes")
    for run_id, r in runs.items():
        r["ms"] = (r["end"] - r["start"]).total_seconds() * 1000
        print(f"{run_id:30} {r['kind']:16} {r['steps']:5} {r['llm']:5} {r['tools']:5} {r['prompt']:7} "
              f"{r['completion']:7} {r['cost']:8.4f} {r['ms']:9.1f}  {'; '.join(r['errors'] + r['outcomes'])}")
    def total(key: str) -> float:
        return sum(r[key] for r in runs.values())

    print(f"\n{len(runs)} runs · {total('steps')} steps · {total('llm')} model calls · {total('tools')} tool calls · "
          f"tokens {total('prompt')} in / {total('completion')} out · {total('ms'):.0f} ms · "
          f"{sum(len(r['errors']) for r in runs.values())} errors · {total('fallbacks')} fallbacks · "
          f"{sum(len(r['outcomes']) for r in runs.values())} stopped/blocked")
    if runs:
        print(f"cost: total ${total('cost'):.4f} · avg ${total('cost') / len(runs):.4f} per run · "
              f"avg {total('ms') / len(runs):.0f} ms per run")
        kinds: dict[str, list[dict]] = {}
        for r in runs.values():
            kinds.setdefault(r["kind"], []).append(r)
        for kind, rs in kinds.items():  # an average over every run hides what one kind (a family question) costs
            print(f"  {kind}: {len(rs)} runs · avg ${sum(r['cost'] for r in rs) / len(rs):.4f} · "
                  f"avg {sum(r['ms'] for r in rs) / len(rs):.0f} ms")
    if latencies:
        print(f"model latency: p50 {_pct(latencies, 50):.0f} ms · p95 {_pct(latencies, 95):.0f} ms (n={len(latencies)})")
    return 0


# More fixture weeks for the family Q&A cases (week 3 round 3), so the questions are not all asked about one
# pattern. A qa case picks one with "week"; without it, the scripted demo week (runtime.WEEK). The question is
# asked on the week's last day.
FIXTURE_WEEKS = {
    # every dose taken; a fall on Wednesday (urgent alert), knee pain Thu and Fri (the family alerted on Fri)
    "fall": [
        ("Mon", [("check_in", ""), ("button", "taken")]),
        ("Tue", [("check_in", ""), ("button", "taken")]),
        ("Wed", [("check_in", ""), ("text", "took my tablet, but I fell in the bathroom this morning")]),
        ("Thu", [("check_in", ""), ("text", "took my tablet. my knee hurts")]),
        ("Fri", [("check_in", ""), ("text", "took my tablet, knee still hurts")]),
    ],
    # today is Wednesday: missed Monday and Wednesday (the family alerted on Wed), taken Tuesday, no symptoms
    "two-missed": [
        ("Mon", [("check_in", ""), ("text", "I didn't take my tablet today")]),
        ("Tue", [("check_in", ""), ("button", "taken")]),
        ("Wed", [("check_in", ""), ("text", "forgot my tablet again, otherwise I feel fine")]),
    ],
}


def _fixture_week(week: str) -> list:
    if week == "demo":
        from .runtime import WEEK

        return WEEK
    return FIXTURE_WEEKS[week]


def _demo_state(week: str = "demo") -> dict:
    """A fresh agent that has lived through a fixture week (the scripted demo week by default), for Q&A.
    "today" is the week's last day, the day the question is asked."""
    days = _fixture_week(week)
    agent = _agent()
    # replay the week with the fast keyword reader, so the fixture is the same every time (the suite sets
    # SUKHAMANO_READER=llm for the elder replies, which would otherwise read the fixture with the model too)
    saved = {k: os.environ.pop(k, None) for k in ("LLM_BASE_URL", "SUKHAMANO_READER")}
    try:
        for day, (_label, events) in enumerate(days, start=1):
            for kind, text in events:
                _run(agent, "qa", kind, text, day)
    finally:
        os.environ.update({k: v for k, v in saved.items() if v is not None})
    return {"agent": agent, "state": agent.get_state({"configurable": {"thread_id": "qa"}}).values,
            "today": len(days)}


def qa(question: str, raw: bool) -> int:
    from . import llm

    if not llm.available():
        print("Family Q&A needs the model: start SubAPI and set LLM_BASE_URL, or install and sign in "
              "to Claude Code (see README).")
        return 2
    fallback = " (falls back to the claude command if SubAPI is down)" if llm.backend() == "subapi" else ""
    print(f"model backend: {llm.backend()}{fallback}")
    demo = _demo_state()
    if raw:
        trace.new_run("raw_loop")
        answer, steps = raw_loop.answer(question, demo["state"], today=5)
        print(f"\n[raw loop] {steps} model call(s)\n{answer}")
    else:
        out = _run(demo["agent"], "qa", "family_question", question, 5)
        print(f"\n[LangGraph] {out['reason']}\n{out['sent'][0]['text']}")
    print(f"\ntrace: {os.getenv('SUKHAMANO_TRACE_FILE', 'traces/trace.jsonl')}")
    return 0


def main(argv: list[str]) -> int:
    from dotenv import load_dotenv

    load_dotenv()
    os.environ["WHATSAPP_TOKEN"] = ""  # never send from the command line; "" survives later load_dotenv() calls (D-051)
    if not argv or argv[0].replace(".", "", 1).isdigit():  # old form: python -m sukhamano [pause]
        argv = ["week", *argv]
    parser = argparse.ArgumentParser(prog="python -m sukhamano", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_ask = sub.add_parser("ask", help="one elder message per day; prints the decisions")
    p_ask.add_argument("messages", nargs="+")
    p_ask.add_argument("--day", type=int, default=1, help="day of the first message (1 = Mon)")
    p_ask.add_argument("--llm", action="store_true", help="the model reads the text instead of keywords")
    p_eval = sub.add_parser("eval", help="run the golden set")
    p_eval.add_argument("--llm", action="store_true", help="read text with the model instead of keywords")
    p_eval.add_argument("--report", type=Path, help="also write the per-case results as JSON here")
    p_eval.add_argument("--set", dest="case_set", choices=["golden", "regression", "qa"], default="golden",
                        help="golden (45 cases, the default), regression (15 of them, by id) or qa (family Q&A, "
                             "calls the model)")
    p_eval.add_argument("--loop", choices=["graph", "raw"], default="graph",
                        help="--set qa only: LangGraph tool loop (default) or the hand-written loop")
    for name in ("qa", "raw"):
        p = sub.add_parser(name, help=f"family question ({'hand-written loop' if name == 'raw' else 'LangGraph'})")
        p.add_argument("question")
    p_trace = sub.add_parser("trace", help="summarize a trace file: per run and totals")
    p_trace.add_argument("file", nargs="?", type=Path,
                         default=Path(os.getenv("SUKHAMANO_TRACE_FILE", "traces/trace.jsonl")))
    p_suite = sub.add_parser("suite", help="week-3 eval suite: 5 quality dimensions over 5 case sets (calls the model)")
    p_suite.add_argument("--split", choices=["dev", "holdout", "all"], default="dev",
                         help="dev (tune on it, the default), holdout (run once at the end) or all")
    p_suite.add_argument("--runs", type=int, default=1, help="repeat the whole suite N times to see the variance")
    p_suite.add_argument("--sets", default="decision,qa,voice,rx,guard",
                         help="comma list of decision, qa, voice, rx, guard")
    p_suite.add_argument("--weaken", help="deliberately break the agent: small-model, no-tools, no-history, "
                                          "no-guard, keyword-reader, swap-dose, hide-symptoms, downgrade-urgent, "
                                          "wrong-day, no-alerts, verbose, first-part-only, ignore-cutoff, drop-today, "
                                          "first-clause, ignore-readable, drop-medicine, obey-notes or scramble-timing")
    p_suite.add_argument("--no-judge", action="store_true", help="code checks only (no completeness or tone)")
    p_suite.add_argument("--label", help="write evals/reports/LABEL.json")
    p_suite.add_argument("--cases", help="only these case ids, comma-separated (to re-run one change's cases)")
    p_rg = sub.add_parser("regrade", help="re-score a stored suite report with today's code checks (no model calls)")
    p_rg.add_argument("report", type=Path)
    p_jc = sub.add_parser("judge-check", help="LLM judge vs the hand labels in evals/judge_labels.json")
    p_jc.add_argument("--label", default="judge-agreement")
    p_week = sub.add_parser("week", help="replay the scripted demo week (printed, never sent)")
    p_week.add_argument("pause", nargs="?", type=float, default=0.5)
    args = parser.parse_args(argv)

    if args.cmd == "ask":
        ask(args.messages, args.day, args.llm)
        return 0
    if args.cmd == "eval" and args.case_set == "qa":
        return evaluate_qa(args.loop, args.report)
    if args.cmd == "eval":
        return evaluate(args.llm, args.report, args.case_set)
    if args.cmd == "trace":
        return summarize_trace(args.file)
    if args.cmd in ("qa", "raw"):
        return qa(args.question, raw=args.cmd == "raw")
    if args.cmd in ("suite", "judge-check", "regrade"):
        from . import evalsuite

        if args.cmd == "regrade":
            evalsuite.regrade(args.report)
            return 0
        if args.cmd == "judge-check":
            evalsuite.judge_check(args.label)
            return 0
        sets = tuple(s.strip() for s in args.sets.split(",") if s.strip())
        if args.cases:
            os.environ["SUKHAMANO_EVAL_CASES"] = args.cases
        report = evalsuite.suite(args.split, args.runs, sets, args.weaken, not args.no_judge, args.label)
        return 0 if report["dimensions"].get("overall", {}).get("mean", 0) >= 0.9 else 1
    from .runtime import simulate_week

    simulate_week(pause=args.pause)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
