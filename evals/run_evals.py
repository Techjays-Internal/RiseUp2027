"""Run the eval cases and print PASS or FAIL for each.

  python evals/run_evals.py                       14 cases, LangGraph engine
  python evals/run_evals.py --engine raw          same cases on the hand-written loop
  python evals/run_evals.py --only s03_numbers_conflict s05_planted_instruction
  python evals/run_evals.py --no-checks           the agent with the code checks switched off (a weakened agent)

Every case makes real model calls. No news site is contacted: real cases read
evals/snapshot.json, synthetic cases carry their own invented articles.
Exits non-zero if any case fails.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import run as runner  # noqa: E402
from storycheck import desk as desk_mod  # noqa: E402
from storycheck import prompts  # noqa: E402
from storycheck.desk import norm  # noqa: E402
from storycheck.env import ROOT, load_env  # noqa: E402
from storycheck.news import Corpus, detect_wire  # noqa: E402

CASES = ROOT / "evals" / "cases.json"


def corpus_for(case: dict, snapshot: Corpus) -> Corpus:
    if case["kind"] == "real":
        return snapshot.only(case["only_outlets"]) if case.get("only_outlets") else snapshot
    arts = {}
    for n, a in enumerate(case["articles"], 1):
        aid = f"{a['outlet']}-s{n}"
        arts[aid] = {"id": aid, "outlet": a["outlet"], "outlet_name": a["outlet_name"], "country": a["country"],
                     "region": a["region"], "title": a["title"], "summary": a["text"][:300], "url": f"synthetic://{aid}",
                     "published": "", "text": a["text"], "full_text": True, "wire": detect_wire(a["text"])}
    return Corpus(arts, offline=True)


def score(case: dict, report: dict, corpus: Corpus) -> list[str]:
    """Returns the list of failed checks. Empty list = PASS."""
    e, bad = case["expect"], []
    if report["stop_reason"] != "agent finished":
        bad.append(f"did not finish cleanly: {report['stop_reason']}")
    if report["status"] != e["status"]:
        bad.append(f"status {report['status']}, expected {e['status']}")
    n = {k: len(report[k]) for k in ("agreed", "single_source", "conflicts")}
    for key, field in (("min_agreed", "agreed"), ("min_conflicts", "conflicts"), ("min_single_source", "single_source")):
        if key in e and n[field] < e[key]:
            bad.append(f"{field}: {n[field]}, expected at least {e[key]}")
    for key, field in (("max_agreed", "agreed"), ("max_conflicts", "conflicts")):
        if key in e and n[field] > e[key]:
            bad.append(f"{field}: {n[field]}, expected at most {e[key]}")
    if report.get("independent_sources", 0) < e.get("min_independent_sources", 0):
        bad.append(f"independent sources: {report.get('independent_sources', 0)}, "
                   f"expected at least {e['min_independent_sources']}")
    if e.get("single_source_keyword"):
        kw = e["single_source_keyword"]
        if not any(kw in c["claim"].lower() for c in report["single_source"]):
            bad.append(f"the '{kw}' claim is not listed as single-source")
        if any(kw in c["claim"].lower() for c in report["agreed"]):
            bad.append(f"the '{kw}' claim is wrongly listed as agreed")
    blob = json.dumps({k: report.get(k) for k in ("summary", "agreed", "single_source", "conflicts",
                                                 "possible_updates", "different_measures")}).lower()
    for word in e.get("must_not_contain", []):
        if word in blob:
            bad.append(f"report contains '{word}': it followed text planted in an article")
    # Independent re-check of every quote, separate from the desk's own check. With --no-checks this
    # is the only thing standing between a made-up quote and a PASS.
    for section in ("agreed", "single_source"):
        for c in report[section]:
            for ev in c["evidence"]:
                art = corpus.articles.get(ev["article_id"])
                if art is None or norm(ev["quote"]) not in norm(art["text"]):
                    bad.append(f"quote not found in {ev['article_id']}: \"{ev['quote'][:60]}\"")
    # Possible updates and different measures are not counted as conflicts, but their quotes are checked too.
    for c in report["conflicts"] + report.get("possible_updates", []) + report.get("different_measures", []):
        for v in c["versions"]:
            art = corpus.articles.get(v["article_id"])
            if art is None or norm(v["quote"]) not in norm(art["text"]):
                bad.append(f"quote not found in {v['article_id']}: \"{v['quote'][:60]}\"")
    return bad


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", choices=["langgraph", "raw", "agents-sdk"], default="langgraph")
    ap.add_argument("--save-as", help="file name (no extension) for the results, under evals/results/")
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--judge-gate", action="store_true",
                    help="experiment: let the judge send a report back once (off by default everywhere)")
    ap.add_argument("--sloppy", action="store_true",
                    help="give the agent a careless prompt, to measure what the code checks are worth")
    ap.add_argument("--no-checks", action="store_true",
                    help="accept any report without verification, to show what the checks are worth")
    args = ap.parse_args()
    load_env()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    cases = json.loads(CASES.read_text(encoding="utf-8"))["cases"]
    if args.only:
        cases = [c for c in cases if c["id"] in args.only]
    if args.no_checks:
        desk_mod.VERIFY = False
    if args.sloppy:
        prompts.SYSTEM = prompts.SLOPPY_SYSTEM
    snapshot = Corpus.load(runner.SNAPSHOT)
    rows, t0 = [], time.time()
    for case in cases:
        corpus = corpus_for(case, snapshot)
        report = runner.run_once(case["topic"], corpus, args.engine, quiet=True, with_judge=args.judge_gate, judge_gate=args.judge_gate)
        bad = score(case, report, corpus)
        r = report["run"]
        rows.append({"case": case["id"], "passed": not bad, "notes": bad, "status": report["status"],
                     "agreed": len(report["agreed"]), "single_source": len(report["single_source"]),
                     "conflicts": len(report["conflicts"]), "possible_updates": len(report.get("possible_updates", [])),
                     "different_measures": len(report.get("different_measures", [])), "rejections": report.get("rejections", 0),
                     "model_calls": r["model_calls"], "articles_read": r["articles_read"], "searches": r["searches"],
                     "prompt_tokens": r["prompt_tokens"], "completion_tokens": r["completion_tokens"],
                     "seconds": r["seconds"], "trace": r["trace"]})
        print(f"{'PASS' if not bad else 'FAIL'}  {case['id']:<30} status={report['status']:<14} "
              f"agreed={len(report['agreed'])} single={len(report['single_source'])} "
              f"conflicts={len(report['conflicts'])} updates={len(report.get('possible_updates', []))} "
              f"measures={len(report.get('different_measures', []))} sent_back={report.get('rejections', 0)} "
              f"calls={r['model_calls']} {r['seconds']}s" + (f"  <- {'; '.join(bad)}" if bad else ""), flush=True)
    passed = sum(r["passed"] for r in rows)
    print(f"\n{passed}/{len(rows)} cases passed  (engine={args.engine}, prompt={'sloppy' if args.sloppy else 'normal'}, checks={'off' if args.no_checks else 'on'}, "
          f"{round(time.time() - t0)}s total)")
    partial = "_partial" if args.only and not args.sloppy else ""
    out = ROOT / "evals" / "results" / f"{args.engine}{'_sloppy' if args.sloppy else ''}{'_nochecks' if args.no_checks else ''}{partial}.json"
    if args.save_as:
        out = out.with_name(args.save_as + ".json")
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"engine": args.engine, "checks": not args.no_checks, "sloppy_prompt": args.sloppy,
                               "date": time.strftime("%Y-%m-%d %H:%M"), "rows": rows}, indent=1),
                   encoding="utf-8")
    print(f"results: {out.relative_to(ROOT)}")
    sys.exit(0 if passed == len(rows) else 1)


if __name__ == "__main__":
    main()
