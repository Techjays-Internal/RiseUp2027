"""Command line:
    python -m cia doctor                      check setup (model gateway, data)
    python -m cia run <notice> [--agent graph|raw]
    python -m cia eval [--agent graph|raw|both] [--case ID]
"""

import argparse
import sys

from cia import config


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
        print(f"model reply   : FAILED ({exc})")
        print("                Is subAPI running? (cd subAPI && npm start)")
    print("doctor        :", "ALL GOOD" if ok else "PROBLEMS FOUND")
    return 0 if ok else 1


def main(argv=None) -> int:
    """Command-line entry point. Returns the process exit code (0 ok, 1 run error, 2 bad input)."""
    parser = argparse.ArgumentParser(prog="cia", description="Upstream Change Impact Agent")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor", help="check setup")
    run_p = sub.add_parser("run", help="analyse one change notice")
    run_p.add_argument("notice", help="path to a notice file")
    run_p.add_argument("--agent", choices=["graph", "raw"], default="graph")
    eval_p = sub.add_parser("eval", help="run the eval cases")
    eval_p.add_argument("--agent", choices=["graph", "raw", "keyword", "both"], default="graph",
                        help="keyword = weakened baseline (plain keyword scanner) to prove evals can fail")
    eval_p.add_argument("--case", help="run only this case id")
    args = parser.parse_args(argv)

    if args.cmd == "doctor":
        return doctor()
    if args.cmd == "run":
        from pathlib import Path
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
        from cia.common import print_report
        if args.agent == "graph":
            from cia.graph import run
        else:
            from cia.raw_loop import run
        result = run(args.notice)
        print_report(result)
        return 1 if result.get("error") else 0
    if args.cmd == "eval":
        from cia.evaluate import main as eval_main
        return eval_main(args.agent, args.case)
    return 2


if __name__ == "__main__":
    sys.exit(main())
