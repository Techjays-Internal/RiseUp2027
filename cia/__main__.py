"""Command line:
    python -m cia doctor                      check setup (model gateway, data)
    python -m cia tools                       list the agent's tools and their input schemas
    python -m cia traces [--last N]           cost, latency, errors and guards across saved runs
    python -m cia run <notice> [--agent graph|raw] [--save-report [--yes]]
    python -m cia eval [--agent graph|raw|keyword|both] [--set dev|heldout --final] [--repeat N] [--judge]
    python -m cia judge-labels <results.json...>   export verdicts for hand-labelling
    python -m cia judge-run <results.json...>      grade saved runs with the current rubric
    python -m cia judge-agree [--rubric v1|v2]     judge vs human agreement
"""

import argparse
import json
import sys
from pathlib import Path

from cia import config


def show_tools() -> int:
    """Print every tool with its description and the JSON schema its arguments are validated against."""
    from cia.tools import TOOLS
    for name, (_, schema, desc) in TOOLS.items():
        props = schema.model_json_schema().get("properties", {})
        args = {k: v.get("type", "any") + ("" if "default" not in v else f" = {v['default']}")
                for k, v in props.items()}
        print(f"{name}\n  {desc}\n  args: {json.dumps(args) if args else '(none)'}\n")
    print("All tools are read-only. Arguments are validated before a tool runs; errors come back to "
          "the model as plain sentences.")
    return 0


def save_report(result: dict, confirmed: bool = False) -> Path | None:
    """The agent's only write action. It never happens without a human saying yes: either the
    --yes flag or typing 'yes' at the prompt. Anything else (including no terminal) skips it."""
    from cia.common import report_markdown
    path = config.REPORTS_DIR / f"{result['run_id']}.md"
    if not confirmed:
        try:
            answer = input(f"Write this report to {path}? Type 'yes' to confirm: ")
        except EOFError:
            answer = ""
        if answer.strip().lower() != "yes":
            print("report not saved (no confirmation)")
            return None
    config.REPORTS_DIR.mkdir(exist_ok=True)
    path.write_text(report_markdown(result), encoding="utf-8")
    print(f"report saved: {path}")
    return path


def doctor() -> int:
    """Check the setup: model gateway reachable, model replies, projects and notices present."""
    ok = True
    print(f"model gateway : {config.LLM_BASE_URL}  (model '{config.LLM_MODEL}')")
    projects = ([p.name for p in config.PROJECTS_DIR.iterdir() if p.is_dir()]
                if config.PROJECTS_DIR.is_dir() else [])
    notices = sorted(p.name for p in config.NOTICES_DIR.glob("*.md"))
    print(f"projects      : {len(projects)} -> {', '.join(sorted(projects))}")
    print(f"notices       : {len(notices)} -> {', '.join(notices)}")
    ok &= bool(projects) and bool(notices)
    try:
        from openai import OpenAI
        client = OpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY, timeout=120)
        reply = client.chat.completions.create(
            model=config.LLM_MODEL, messages=[{"role": "user", "content": "Reply with only: pong"}])
        print(f"model reply   : {reply.choices[0].message.content.strip()!r}  OK")
    except Exception as exc:
        ok = False
        from cia.llm import GATEWAY_HINT
        print(f"model reply   : FAILED ({exc})")
        print(f"                {GATEWAY_HINT}")
    print("doctor        :", "ALL GOOD" if ok else "PROBLEMS FOUND")
    return 0 if ok else 1


def main(argv=None) -> int:
    """Command-line entry point. Returns the process exit code (0 ok, 1 run error, 2 bad input)."""
    parser = argparse.ArgumentParser(prog="cia", description="Upstream Change Impact Agent")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor", help="check setup")
    sub.add_parser("tools", help="list the agent's tools and their input schemas")
    tr_p = sub.add_parser("traces", help="summarise saved runs: cost, latency, errors, guards (no tokens)")
    tr_p.add_argument("--last", type=int, help="only the newest N traces")
    run_p = sub.add_parser("run", help="analyse one change notice")
    run_p.add_argument("notice", help="path to a notice file")
    run_p.add_argument("--agent", choices=["graph", "raw"], default="graph")
    run_p.add_argument("--save-report", action="store_true",
                       help="write the report to reports/<run_id>.md (asks for confirmation first)")
    run_p.add_argument("--yes", action="store_true", help="confirm --save-report without asking")
    eval_p = sub.add_parser("eval", help="run the eval cases")
    eval_p.add_argument("--agent", choices=["graph", "raw", "keyword", "both"], default="graph",
                        help="keyword = weakened baseline (plain keyword scanner) to prove evals can fail")
    eval_p.add_argument("--case", help="run only this case id")
    eval_p.add_argument("--set", dest="case_set", choices=["dev", "heldout", "all"], default="dev",
                        help="dev = tune on it (default); heldout = run once at the end (needs --final)")
    eval_p.add_argument("--notice", action="append", dest="notices",
                        help="only cases of this notice file name (repeatable)")
    eval_p.add_argument("--final", action="store_true", help="confirm this is the one held-out run")
    eval_p.add_argument("--repeat", type=int, default=1, help="run N times and report the spread")
    eval_p.add_argument("--judge", action="store_true",
                        help="also grade reasons/fixes with the LLM judge (actionability)")
    lab_p = sub.add_parser("judge-labels", help="export judged verdicts to evals/judge_labels.csv "
                                                "for hand-labelling (no tokens)")
    lab_p.add_argument("results", nargs="+", help="saved eval result files (evals/results/*.json)")
    agree_p = sub.add_parser("judge-agree",
                             help="agreement between your labels and the LLM judge (no tokens)")
    agree_p.add_argument("--rubric", choices=["v1", "v2"], help="rubric version (default: current)")
    rj_p = sub.add_parser("judge-run", help="grade the verdicts of saved runs with the current rubric "
                          "(cached items are free; new ones call the judge model)")
    rj_p.add_argument("results", nargs="+", help="evals/results/<run>.json files")
    args = parser.parse_args(argv)

    if args.cmd == "doctor":
        return doctor()
    if args.cmd == "tools":
        return show_tools()
    if args.cmd == "traces":
        from cia.observe import main as traces_main
        return traces_main(args.last)
    if args.cmd == "run":
        notice = Path(args.notice)
        if not notice.is_file():
            print(f"error: notice file not found: {notice}")
            print(f"available notices: {', '.join(sorted(p.name for p in config.NOTICES_DIR.glob('*.md')))}")
            return 2
        from cia.common import NoticeError, read_notice
        try:
            read_notice(notice)
        except NoticeError as exc:
            print(f"error: {exc}: {notice}")
            return 2
        from cia.llm import gateway_problem
        if problem := gateway_problem():
            print(f"error: {problem}")
            return 2
        from cia.common import print_report
        if args.agent == "graph":
            from cia.graph import run
        else:
            from cia.raw_loop import run
        result = run(args.notice)
        print_report(result)
        if args.save_report:
            save_report(result, confirmed=args.yes)
        return 1 if result.get("error") else 0
    if args.cmd == "eval":
        if args.case_set == "heldout" and not args.final and not args.case:
            print("error: the held-out set is run once, at the end. Add --final to confirm.")
            return 2
        if args.repeat < 1:
            print("error: --repeat must be 1 or more")
            return 2
        from cia.evaluate import main as eval_main
        return eval_main(args.agent, args.case, args.case_set, args.repeat, args.judge, args.notices)
    if args.cmd == "judge-labels":
        from cia.judge import LABELS_FILE, export_labels
        from cia.quality import load_trace
        results = []
        for f in args.results:
            report = json.loads(Path(f).read_text(encoding="utf-8"))
            results += [load_trace(t)["result"] for t in report["summary"]["traces"]]
        n = export_labels(results)
        print(f"wrote {n} verdicts to {LABELS_FILE}. Fill the 'human' column with PASS or FAIL, "
              "then run: python -m cia judge-agree")
        return 0
    if args.cmd == "judge-run":
        from cia.evaluate import _judge
        from cia.quality import load_trace
        results = []
        for f in args.results:
            report = json.loads(Path(f).read_text(encoding="utf-8"))
            results += [load_trace(t)["result"] for t in report["summary"]["traces"]]
        rep = _judge(dict(enumerate(results)))
        print(f"rubric {rep['rubric']}: {rep['pass']}/{rep['judged']} pass "
              f"({rep['new_model_calls']} new judge calls)")
        return 0
    if args.cmd == "judge-agree":
        from cia.judge import LABELS_FILE, agreement
        if not LABELS_FILE.is_file():
            print(f"error: {LABELS_FILE} not found. Run judge-labels first.")
            return 2
        a = agreement(rubric=args.rubric)
        print(f"labelled {a['labelled']}, compared with judge {a['compared']}, agree {a['agree']}"
              + (f" ({a['agreement']:.0%})" if a["agreement"] is not None else ""))
        for d in a["disagreements"]:
            print(f"  {d['project']} [{d['change']}]: you {d['human']}, judge {d['judge']}"
                  f" - {d['judge_why']}")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
