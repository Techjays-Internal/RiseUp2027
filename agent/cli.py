"""sherlog investigate --logs <parquet> --from <iso> --to <iso>"""
from __future__ import annotations

import argparse
import pathlib
import sys

from dotenv import load_dotenv

from agent.engine import investigate, write_report
from agent.schemas import Period
from agent.store import LogStore, parse_time

ROOT = pathlib.Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> int:
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser(prog="sherlog")
    sub = ap.add_subparsers(dest="cmd", required=True)
    inv = sub.add_parser("investigate", help="investigate one time period of HTTP logs")
    inv.add_argument("--logs", required=True, help="parquet file of requests (e.g. evals/cases/dev/<id>/window.parquet)")
    inv.add_argument("--from", dest="start", required=True, help="ISO-8601 start (UTC)")
    inv.add_argument("--to", dest="end", required=True, help="ISO-8601 end (UTC)")
    inv.add_argument("--model", help="LiteLLM model string (default: $SHERLOG_MODEL)")
    inv.add_argument("--max-steps", type=int, default=20)
    inv.add_argument("--engine", default="pydantic_ai", choices=["pydantic_ai", "raw"])
    inv.add_argument("--out", default=str(ROOT / "reports"))
    ui = sub.add_parser("ui", help="local web UI: connect a log file and ask questions in plain English")
    ui.add_argument("--logs", help="path to a .parquet/.csv log file or folder to connect at start-up")
    ui.add_argument("--port", type=int, default=8765)
    ui.add_argument("--no-open", action="store_true", help="do not open the browser")
    ui.add_argument("--engine", default="pydantic_ai", choices=["pydantic_ai", "raw"])
    args = ap.parse_args(argv)
    if args.cmd == "ui":
        from agent.webui.server import serve
        return serve(port=args.port, logs=args.logs, open_browser=not args.no_open, engine=args.engine)

    try:
        period = Period(start=parse_time(args.start), end=parse_time(args.end))
    except ValueError:
        print("error: --from/--to must be ISO-8601, e.g. 2020-07-18T10:00:00Z", file=sys.stderr)
        return 2
    if period.start >= period.end:
        print("error: --from must be before --to", file=sys.stderr)
        return 2
    logs = pathlib.Path(args.logs)
    if not logs.exists():
        print(f"error: logs file not found: {logs}", file=sys.stderr)
        return 2

    report, run, trace = investigate(period, LogStore.from_parquet(logs), model=args.model, max_steps=args.max_steps,
                                      engine=args.engine)
    md, js = write_report(report, run, pathlib.Path(args.out))
    print(f"verdict: {report.verdict.value}{' (incomplete)' if report.incomplete else ''}")
    if run.report is None:
        errs = [e["error"] for e in trace.events if e["type"] == "error"]
        print(f"error:   {errs[-1] if errs else run.stop_reason}", file=sys.stderr)
    print(f"report:  {md}\n         {js}\ntrace:   {trace.path}")
    return 0 if run.report is not None else 1


if __name__ == "__main__":
    raise SystemExit(main())
