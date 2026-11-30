"""Story Check: one story, many outlets. What is agreed, what only one says, where they conflict.

  python run.py "ceasefire talks"                    live feeds, LangGraph engine
  python run.py "ceasefire talks" --engine raw       the hand-written loop
  python run.py "ceasefire talks" --snapshot         saved articles, nothing fetched from news sites
"""
from __future__ import annotations

import argparse
import sys
import time

from storycheck import judge
from storycheck.desk import Desk
from storycheck.term import paint
from storycheck.env import ROOT, load_env
from storycheck.news import Corpus
from storycheck.trace import Tracer

SNAPSHOT = ROOT / "evals" / "snapshot.json"


def engine_run(name: str):
    if name == "raw":
        from storycheck import raw_loop
        return raw_loop.run
    if name == "agents-sdk":
        from storycheck import sdk_agent
        return sdk_agent.run
    from storycheck import graph_agent
    return graph_agent.run


def run_once(topic: str, corpus, engine: str = "langgraph", quiet: bool = False, max_steps: int | None = None,
             with_judge: bool = False, judge_gate: bool = False):
    safe = "".join(ch if ch.isalnum() else "-" for ch in topic.lower())[:30].strip("-")
    tracer = Tracer(f"{engine}-{safe}", quiet=quiet)
    desk = Desk(corpus, topic, tracer)
    if judge_gate:   # experiment, off by default: the judge may send a report back once
        desk.judge = lambda items: judge.judge(items, tracer)
    t0 = time.time()
    kw = {"max_steps": max_steps} if max_steps else {}
    engine_run(engine)(desk, tracer, **kw)
    report = desk.report
    if with_judge and report["stop_reason"] == "agent finished" and (report["agreed"] or report["single_source"]):
        judge.review(report, tracer)   # adds a warning per claim; never changes the report's sections
    report["run"] = {"engine": engine, "seconds": round(time.time() - t0, 1), "model_calls": tracer.own["model_calls"],
                     "prompt_tokens": tracer.own["prompt_tokens"], "completion_tokens": tracer.own["completion_tokens"],
                     "searches": len(desk.searches), "articles_read": len(desk.read),
                     "trace": tracer.path.relative_to(ROOT).as_posix()}
    tracer.save("report.json", report)
    return report


# Assumed prices, USD per million tokens. The same assumption as evals/summarise.py.
PRICE_IN, PRICE_OUT = 3.0, 15.0
STATUS_COLOUR = {"ok": "green", "single_source": "yellow", "no_coverage": "yellow"}


FIGURES = (("conflicts", "CONFLICT (same place and period, figures differ)", "red"),
           ("possible_updates", "POSSIBLE UPDATE (same place and period, the later figure is higher)", "yellow"),
           ("different_measures", "DIFFERENT MEASURES (the figures count different things, not a conflict)", "blue"))


def count_quotes(r: dict) -> int:
    return (sum(len(c["evidence"]) for k in ("agreed", "single_source") for c in r[k])
            + sum(len(c["versions"]) for key, _, _ in FIGURES for c in r.get(key, [])))


def when(v: dict) -> str:
    """2026-12-03T19:15Z -> Dec 3, 19:15 UTC, with the kind of time when it is not the feed's."""
    try:
        t = time.strptime(v.get("published", ""), "%Y-%m-%dT%H:%MZ")
    except (ValueError, TypeError):
        return "time unknown"
    kind = v.get("time_kind", "feed")
    return f"{time.strftime('%b', t)} {t.tm_mday}, {time.strftime('%H:%M', t)} UTC" + ("" if kind == "feed" else f", {kind}")


def figure(v: dict) -> str:
    """The number code found in the quote, with + for "at least". The agent's wording if there is none."""
    n = v.get("number")
    if n is None:
        return v["value"]
    return (f"{int(n):,}" if float(n).is_integer() else f"{n:,}") + ("+" if v.get("floor") else "")


def print_stats(r: dict) -> None:
    run = r["run"]
    quotes = count_quotes(r)
    calls = run["model_calls"]
    cost = (run["prompt_tokens"] * PRICE_IN + run["completion_tokens"] * PRICE_OUT) / 1_000_000
    sent_back = r.get("rejections", 0)
    rows = [("model calls", calls, "searches", run["searches"]),
            ("articles read", run["articles_read"], "quotes checked by code", quotes),
            ("tokens in", f"{run['prompt_tokens']:,}", "tokens out", f"{run['completion_tokens']:,}"),
            ("time", f"{run['seconds']} s", "avg per model call", f"{run['seconds'] / calls:.1f} s" if calls else "-"),
            ("sent back by checks", paint(f"{sent_back:<20}", "yellow" if sent_back else "green"),
             "est. cost", f"${cost:.3f} (assumed rates)")]
    print(f"\n{paint('RUN STATS', 'bold', 'magenta')}")
    for k1, v1, k2, v2 in rows:
        print(f"  {paint(f'{k1:<22}', 'dim')}{v1 if isinstance(v1, str) and v1.startswith(chr(27)) else f'{str(v1):<20}'}{paint(f'{k2:<24}', 'dim')}{v2}")
    print(f"  {paint('trace', 'dim')}                 {run['trace']}")


def heading(n: int, text: str, colour: str) -> None:
    print(f"\n{paint(f'{n}. {text}', 'bold', colour)}")


def print_claim(c: dict, colour: str) -> None:
    n = c.get("independent_sources")
    count = "" if n is None else paint(f"  ({n} independent report{'s' if n != 1 else ''})", "dim")
    print(f"  {paint('*', colour)} {c['claim']}{count}")
    for e in c["evidence"]:
        print(f"      {paint(e['outlet'] + ':', 'bold')} " + paint(f"\"{e['quote']}\"", "dim"))
    if c.get("regional_note"):
        print(paint(f"      {c['regional_note']}", "blue"))


def print_report(r: dict) -> None:
    """The report answers five questions, in this order. Everything in it was established by code,
    except the judge's warnings, which are marked as a model's opinion."""
    src = {s["id"]: s for s in r["sources"]}
    line = paint("-" * 78, "dim")
    status = paint(r["status"], STATUS_COLOUR.get(r["status"], "red"), "bold")
    print(f"\n{line}\n{paint('STORY CHECK: ' + r['topic'], 'bold')}\nstatus: {status}   "
          f"stop reason: {r['stop_reason']}\n{line}")
    print(paint(f"{len(r.get('searches', []))} searches, {count_quotes(r)} quotes checked word for word by code, "
                f"{r.get('rejections', 0)} report(s) sent back by the checks", "dim"))
    flagged = [c for k in ("agreed", "single_source") for c in r[k] if c.get("judge") == "not supported"]

    heading(1, "WHAT OUTLETS AGREE ON (two or more independent reports)", "green")
    for c in r["agreed"]:
        print_claim(c, "green")
        if c in flagged:
            print(paint("      the judge doubts this claim, see section 5", "yellow"))
    if not r["agreed"]:
        print("  Nothing was confirmed by two independent reports.")

    heading(2, "WHAT IS DISPUTED (figures that differ)", "red")
    if not any(r.get(key) for key, _, _ in FIGURES):
        print("  No differing figures were reported.")
    for key, title, colour in FIGURES:
        if r.get(key):
            print(f"  {paint(title, 'bold', colour)}")
        for c in r.get(key, []):
            print(f"  {paint('*', colour)} {c['issue']}")
            wide = max(len(v["outlet"]) for v in c["versions"])
            fig = max(len(figure(v)) for v in c["versions"])
            for n, v in enumerate(c["versions"], 1):
                arrow = f"   -> {c.get('label', key)}" if n == len(c["versions"]) else ""
                print(f"      {paint(v['outlet'].ljust(wide), 'bold')}  {paint(figure(v).ljust(fig), colour)}  "
                      f"{paint('(' + when(v) + ')', 'dim')}  {v.get('counts', '')}{paint(arrow, 'bold', colour)}")
            for v in c["versions"]:
                print(paint(f"          {v['outlet']}: \"{v['quote']}\"", "dim"))

    heading(3, "HOW INDEPENDENT IS THE EVIDENCE", "cyan")
    print(paint(f"  {r.get('outlets_read', 0)} outlets read -> {r.get('independent_sources', 0)} independent reports", "bold"))
    for g in r.get("counted_as_one_source", []):
        a, b = (src[i]["outlet"] for i in g["articles"])
        print(paint(f"  {a} and {b} counted as one report: {g['why']}", "cyan"))
    if r.get("outlets_read") and not r.get("counted_as_one_source"):
        print("  No two outlets read were found to be carrying the same report.")

    heading(4, "WHAT IS MISSING (what the agent did not look at or could not get)", "yellow")
    gaps = [("Found by the search, never read", r.get("found_not_read", [])),
            ("Read but never quoted", [src[i]["outlet"] for i in r.get("read_not_cited", []) if i in src]),
            ("Only a summary was available", [s["outlet"] for s in r["sources"] if not s["full_text"]]),
            ("No coverage found from outlets in", r.get("regions_without_coverage", [])),
            ("Feeds that could not be reached", r.get("feeds_unavailable", []))]
    for label, items in gaps:
        if items:
            print(f"  {paint(label + ':', 'bold')} {', '.join(items)}")
    if not any(items for _, items in gaps):
        print("  Nothing noted.")
    print(paint("  This lists what was not looked at. It does not say an outlet failed to report something.", "dim"))

    heading(5, "WHAT CANNOT BE VERIFIED", "magenta")
    nothing = True
    if r["single_source"]:
        nothing = False
        print(f"  {paint('Resting on one independent report only:', 'bold')}")
        for c in r["single_source"]:
            print_claim(c, "yellow")
    if flagged:
        nothing = False
        print(f"  {paint('Claims that say more than their quotes (the judge is a model and only warns):', 'bold')}")
        for c in flagged:
            print(f"  {paint('!', 'red')} {c['claim']}")
            print(paint(f"      {c.get('judge_reason', '')}", "red"))
    unknown = [c["issue"] for c in r["conflicts"] if c.get("label") == "conflict (time unknown)"]
    if unknown:
        nothing = False
        print(f"  {paint('Differing figures with no publish time to compare:', 'bold')} {'; '.join(unknown)}")
    if r.get("errors"):
        nothing = False
        print(f"  {paint('NOT ACCEPTED. Last errors from the checks:', 'bold', 'red')}")
        for e in r["errors"]:
            print(f"  - {e}")
    j = r.get("judge")
    if r.get("judge_note"):
        print(paint(f"  {r['judge_note']}", "yellow"))
    if j and not j.get("ran"):
        print(paint(f"  The judge did not run: {j['error']}", "yellow"))
    elif not j:
        print(paint("  The judge was not run, so no claim was checked against its quotes.", "dim"))
    if nothing:
        print("  Nothing flagged.")
    if r.get("judge_sent_back"):
        print(paint(f"  {r['judge_sent_back']} report was sent back by the judge before this one (--judge-gate).", "yellow"))

    if r["read_these_two"]:
        print(f"\n{paint('READ THESE TWO', 'bold', 'cyan')}")
        for i in r["read_these_two"]:
            print(f"  {src[i]['outlet']} ({src[i]['country']}): {src[i]['title']}\n    {paint(src[i]['url'], 'dim')}")
    print(f"\n{paint('SOURCES READ', 'bold')}")
    for s in r["sources"]:
        wire = f", wire: {s['wire']}" if s.get("wire") else ""
        full = "" if s["full_text"] else ", summary only"
        print(f"  {paint('[' + s['id'] + ']', 'dim')} {s['outlet']} ({s['country']}), "
              f"source group {s['source_group']}{wire}{full}")
    print_stats(r)


def main() -> None:
    ap = argparse.ArgumentParser(description="Compare how outlets report one story.")
    ap.add_argument("topic")
    ap.add_argument("--engine", choices=["langgraph", "raw", "agents-sdk"], default="langgraph")
    ap.add_argument("--no-judge", action="store_true", help="skip the claim-against-quote judge")
    ap.add_argument("--judge-gate", action="store_true",
                    help="experiment: let the judge send a report back once. Off by default; the judge only warns")
    ap.add_argument("--snapshot", action="store_true", help="use saved articles from evals/snapshot.json")
    args = ap.parse_args()
    load_env()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if args.snapshot:
        corpus = Corpus.load(SNAPSHOT)
    else:
        print("fetching feeds ...", flush=True)
        corpus = Corpus.live()
        print(f"{len(corpus.articles)} articles from {len({a['outlet'] for a in corpus.articles.values()})} outlets",
              flush=True)
    print_report(run_once(args.topic, corpus, args.engine, with_judge=not args.no_judge,
                          judge_gate=args.judge_gate and not args.no_judge))


if __name__ == "__main__":
    main()
