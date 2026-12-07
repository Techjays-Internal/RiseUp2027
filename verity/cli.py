"""verity assess --case evals/cases/<id>            fixture company, offline tools
verity assess --domain acme.com --name "Acme" [--docs ./policies]   live checks on YOUR domain
verity history                                   past assessments (rating, findings, stop reason)
verity prompts show|lint [--mode zero_shot]      print the assembled system prompt / check its quality
verity check [--live]                            is this machine ready? (settings, data, model endpoint)"""
import argparse
import json
import re
from pathlib import Path

from dotenv import load_dotenv

from verity import prompts
from verity.knowledge.taxonomy import SEVERITIES
from verity.storage import store
from verity.sources.env import FixtureEnv, LiveEnv
from verity.agent.llm import OpenAICompatModel
from verity.agent.loop import run_assessment
from verity.reports.master import AREAS, _status, describe, render, risk_rating


_SHOWN_ARGS = ("domain", "weakness", "query", "question")  # allowlist: never print summaries, documents or evidence
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")  # terminal escape codes can come from web pages and documents


def _clean(value, limit: int) -> str:
    return _CONTROL.sub(" ", str(value))[:limit]


def _show(ev: dict) -> None:
    """Print each tool call as it happens, so the run can be watched in the terminal. Never raises."""
    try:
        if ev["type"] == "tool_call":
            try:
                data = json.loads(ev.get("args") or "{}")
            except (ValueError, TypeError):
                data = {}
            data = data if isinstance(data, dict) else {}
            args = " ".join(f"{k}={_clean(data[k], 50)!r}" for k in _SHOWN_ARGS if k in data)
            ok = ev.get("status") == "ok"
            print(f"  {'✓' if ok else '✗'} step {_clean(ev.get('step'), 4)}  {_clean(ev.get('name'), 40)}({args})  "
                  f"{_clean(ev.get('latency_ms'), 8)} ms"
                  + ("" if ok else f"  {_clean(ev.get('status'), 20)}: {_clean(ev.get('result'), 110)}"), flush=True)
        elif ev["type"] == "run_start":
            c = ev.get("company") or {}
            print(f"Assessing {_clean(c.get('name'), 60)} ({_clean(c.get('domain'), 80)})", flush=True)
    except Exception:  # a display-only callback must never stop an assessment
        pass


def _summary(r) -> None:
    """The result on screen: rating, each finding, the top fixes, and what is still open."""
    rating = risk_rating(r.findings, r.unknowns, r.not_assessed, r.stop_reason == "finished")
    print(f"\nOverall risk: {rating} · {len(r.findings)} proven finding(s) · {len(r.unknowns)} open question(s) · "
          f"{len(r.not_assessed)} not assessed · stop={r.stop_reason}")
    order = {s: i for i, s in enumerate(SEVERITIES)}
    fs = sorted(r.findings, key=lambda f: order[f.severity])
    for f in fs:
        print(f"  [{f.severity.upper():<8}] {describe(f)[0]}")
    if fs:
        print("Top actions:")
        for i, f in enumerate(fs[:3], 1):
            print(f"  {i}. {describe(f)[1]}")
    for q in r.unknowns:
        print(f"  ? {_clean(q, 100)}")
    uncovered = [a for a in AREAS if _status(a, r).startswith("**Not covered")]
    if uncovered:
        print("Not covered (nothing known): " + ", ".join(uncovered))


def main(argv=None) -> None:
    load_dotenv()
    ap = argparse.ArgumentParser(prog="verity")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("assess", help="assess one company")
    src = a.add_mutually_exclusive_group(required=True)
    src.add_argument("--case", help="fixture case directory")
    src.add_argument("--domain", help="your own company's domain (passive checks only)")
    a.add_argument("--name", help="company name (live mode)")
    a.add_argument("--docs", help="folder of .md/.txt policy documents (live mode)")
    a.add_argument("--model", help="model name for the OpenAI-compatible endpoint (default: $VERITY_MODEL)")
    a.add_argument("--max-steps", type=int, default=20)
    a.add_argument("--max-tokens", type=int, default=250_000, help="stop cleanly after this many tokens (input + output)")
    sub.add_parser("history", help="list past assessments")
    c = sub.add_parser("check", help="check the setup")
    c.add_argument("--live", action="store_true", help="also make one real model call")
    p = sub.add_parser("prompts", help="show or lint the agent's prompts")
    p.add_argument("action", choices=["show", "lint"])
    p.add_argument("--mode", choices=list(prompts.MODES))
    args = ap.parse_args(argv)

    if args.cmd == "history":
        for r in store.history():
            print(f"{r['created'][:19]}  {r['run_id']}  {r['rating']:<10} {r['company']} ({r['domain']})  "
                  f"findings={len(json.loads(r['findings']))} unknowns={len(json.loads(r['unknowns']))} stop={r['stop_reason']}")
        return
    if args.cmd == "check":
        from verity.check import main as check_main
        raise SystemExit(check_main(args.live))
    if args.cmd == "prompts":
        if args.action == "show":
            pr = prompts.system_prompt(mode=args.mode)
            print(f"<!-- {pr.name} v{pr.version} · {pr.mode} · sha {pr.sha} · {len(pr.text)} chars -->\n{pr.text}")
            return
        problems = prompts.lint()
        print("\n".join(problems) or "prompt lint: OK")
        raise SystemExit(1 if problems else 0)

    if args.case:
        env = FixtureEnv.load(args.case)
    else:
        env = LiveEnv({"name": args.name or args.domain, "domain": args.domain.strip().lower()}, args.docs,
                     progress=lambda t: print(f"    … {_clean(t, 80)}", flush=True))  # deep research takes about a minute
    result = run_assessment(env, OpenAICompatModel(args.model), max_steps=args.max_steps, max_tokens=args.max_tokens, on_event=_show)
    out = Path("out") / result.run_id
    out.mkdir(parents=True, exist_ok=True)
    report = render(env.company, result)
    (out / "report.md").write_text(report)
    store.save(env.company, result, report)
    _summary(result)
    print(f"\nFull report: {out}/report.md\nTrace:       {result.trace_path}")


if __name__ == "__main__":
    main()
