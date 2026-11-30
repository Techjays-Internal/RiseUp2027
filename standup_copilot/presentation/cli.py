"""Command-line entry point: parses arguments and prints results."""
import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path

from standup_copilot.domain.entities.eval_case import CaseResult
from standup_copilot.domain.entities.ingest_report import IngestLine
from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.domain.repositories.agent_engine import AgentRequest
from standup_copilot.domain.rules.meetings import is_valid_slug
from standup_copilot.presentation import di, paths
from standup_copilot.presentation import web_helpers as wh
from standup_copilot.presentation.ingest_lock import ingest_lock
from standup_copilot.presentation.eval_results import (
    RESULTS_DIR,
    summary_line,
    write_results,
)

DEFAULT_DB = Path("data_store/tracker.db")
DEFAULT_ENGINE = "langgraph"  # the framework engine; raw is the measured baseline
REASON_WIDTH = 60
ERROR_WIDTH = 100
EXIT_AUTH = 2


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="standup_copilot")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="extract a standup transcript into the tracker")
    run.add_argument("transcript", type=Path)
    run.add_argument("--date", required=True, type=date.fromisoformat,
                     help="meeting date, YYYY-MM-DD")
    run.add_argument("--model", default=None, help="model override (default: OPENAI_MODEL)")
    run.add_argument("--db", type=Path, default=DEFAULT_DB)
    run.add_argument("--engine", default=DEFAULT_ENGINE, choices=sorted(di.ENGINES),
                     help="agent engine (default: %(default)s)")
    run.add_argument("--seed", type=Path, default=None,
                     help="JSON list of tracker items to load before the run")
    run.add_argument("--max-steps", type=int, default=12)

    tracker = sub.add_parser("tracker", help="inspect the tracker")
    tracker_sub = tracker.add_subparsers(dest="tracker_command", required=True)
    listing = tracker_sub.add_parser("list", help="list tracker items")
    listing.add_argument("--open", action="store_true", help="only open items")
    target = listing.add_mutually_exclusive_group()
    target.add_argument("--db", type=Path, default=DEFAULT_DB)
    target.add_argument("--meeting", default=None, metavar="SLUG",
                        help="a meeting's tracker (<meetings dir>/<slug>.db)")

    ing = sub.add_parser("ingest", help="ingest new meeting transcripts from email")
    ing.add_argument("--since", type=date.fromisoformat, default=None,
                     help="only emails after this date, YYYY-MM-DD")
    ing.add_argument("--dry-run", action="store_true", help="report only; write nothing")
    ing.add_argument("--retry-failed", action="store_true",
                     help="reset attempts for failed items")
    ing.add_argument("--non-interactive", action="store_true",
                     help="accepted for compatibility; ingest never opens a browser")
    ing.add_argument("--engine", default=DEFAULT_ENGINE, choices=sorted(di.ENGINES),
                     help="agent engine (default: %(default)s)")
    ing.add_argument("--model", default=None, help="model override (default: OPENAI_MODEL)")

    rem = sub.add_parser("remind", help="send the morning digest (when due) and "
                                        "pre-standup briefs; run every few minutes")
    rem.add_argument("--test-digest", action="store_true",
                     help="send a digest now, marked [test]; the real one still goes out")

    ev = sub.add_parser("eval", help="run the eval suite and grade every case")
    ev.add_argument("--engine", default=DEFAULT_ENGINE, choices=sorted(di.ENGINES),
                    help="agent engine (default: %(default)s)")
    ev.add_argument("--model", default=None, help="model override (default: OPENAI_MODEL)")
    ev.add_argument("--only", nargs="+", default=None, metavar="ID",
                    help="run only these case ids")
    ev.add_argument("--cases", type=Path, default=Path("evals/cases"))
    ev.add_argument("--out", type=Path, default=RESULTS_DIR)
    return parser


def _load_seed(path: Path) -> list[TrackerItem]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError(f"{path}: seed must be a JSON list of tracker items")
    return [TrackerItem.model_validate(entry) for entry in raw]


def _run(args: argparse.Namespace) -> int:
    transcript = args.transcript.read_text(encoding="utf-8")
    seed = _load_seed(args.seed) if args.seed else None
    use_case, repo = di.build_process_transcript(args.db, args.engine, args.model)
    if seed is not None:
        repo.seed(seed)
        print(f"seeded {len(seed)} items")

    result = use_case.execute(AgentRequest(transcript, args.date, args.max_steps))

    if result.extraction is not None:
        print("extraction:")
        print(result.extraction.model_dump_json(indent=2))
    print(f"writes: {json.dumps(result.writes)}")
    print(f"trace: {json.dumps(result.trace_summary)} steps={result.steps}")
    print(f"trace file: {result.trace_location}")
    if result.error is not None:
        print(f"error: {result.error}", file=sys.stderr)
        return 1
    return 0


def _format(item: TrackerItem) -> str:
    due = f" due {item.due_date}" if item.due_date else ""
    return f"#{item.id} [{item.type}/{item.state}] {item.summary} (owner: {item.owner}{due})"


def _meeting_db(slug: str) -> Path:
    """The tracker for a meeting slug. The slug is validated: it becomes a file name."""
    if not is_valid_slug(slug):
        raise ValueError(f"invalid meeting slug '{slug}' (use lowercase letters, digits, '-')")
    directory = paths.meetings_dir()
    path = directory / f"{slug}.db"
    if not path.is_file():
        known = ", ".join(sorted(p.stem for p in directory.glob("*.db"))) or "none"
        raise ValueError(f"no tracker for meeting '{slug}' (known: {known})")
    return path


def _tracker_list(args: argparse.Namespace) -> int:
    db = _meeting_db(args.meeting) if args.meeting is not None else args.db
    items = di.build_list_items(db).execute(open_only=args.open)
    for item in items:
        print(_format(item))
    if not items:
        print("no items")
    return 0


def _cell(value) -> str:
    return "-" if value is None else str(value)


def _row(r: CaseResult) -> list[str]:
    reason = r.reasons[0] if r.reasons else ""
    if len(reason) > REASON_WIDTH:
        reason = reason[: REASON_WIDTH - 3] + "..."
    return [
        r.case_id, r.verdict, f"{r.matched}/{r.expected}", str(r.extras), str(r.steps),
        f"{_cell(r.tokens_in)}/{_cell(r.tokens_out)}",
        "-" if r.latency_ms is None else f"{r.latency_ms}ms", reason,
    ]


def _table(results: list[CaseResult]) -> str:
    header = ["case", "verdict", "matched", "extras", "steps", "tokens in/out",
              "latency", "first reason"]
    rows = [header] + [_row(r) for r in results]
    widths = [max(len(row[i]) for row in rows) for i in range(len(header))]
    lines = [" | ".join(c.ljust(w) for c, w in zip(row, widths)).rstrip() for row in rows]
    lines.insert(1, "-+-".join("-" * w for w in widths))
    return "\n".join(lines)


def _progress(index: int, total: int, case_id: str) -> None:
    print(f"[{index}/{total}] {case_id} ...", file=sys.stderr, flush=True)


def _eval(args: argparse.Namespace) -> int:
    suite_runner = di.build_eval_suite(args.engine, args.model, cases_root=args.cases)
    model = di.resolve_model_name(args.model)
    started = datetime.now()
    suite = suite_runner.execute(args.engine, model, args.only, on_case_start=_progress)
    finished = datetime.now()
    if not suite.results:
        raise ValueError(f"no eval cases found in {args.cases}")
    path = write_results(suite, args.out, started, finished)
    print(_table(suite.results))
    print(summary_line(suite))
    print(f"results: {path}")
    return 1 if suite.errored else 0


def _ingest_row(line: IngestLine) -> str:
    if line.error:
        detail = line.error
    elif line.writes:
        detail = wh.writes_text(line.writes)
    else:
        detail = "-"
    if len(detail) > ERROR_WIDTH:
        detail = detail[: ERROR_WIDTH - 3] + "..."
    day = line.meeting_date.isoformat() if line.meeting_date else "-"
    meeting = wh.meeting_label(line) or "-"
    return " | ".join([day, meeting, line.outcome, detail])


def _print_sign_in_needed() -> None:
    _print_needs_sign_in(di.list_accounts())


def _print_needs_sign_in(accounts) -> None:
    for account in accounts:
        if account.status == "needs_sign_in":
            print(f"account {account.email} needs sign-in: connect it again in the web page")


def _print_sign_in_needed_quietly() -> None:
    """Best effort while an auth error is propagating: it must never replace that
    error, so no migration (no network) and any failure just skips the lines."""
    try:
        accounts = di.list_accounts(migrate=False)
    except Exception:
        return
    _print_needs_sign_in(accounts)


def _ingest(args: argparse.Namespace) -> int:
    with ingest_lock(paths.ingest_lock_path()) as acquired:
        if not acquired:  # e.g. launchd fired while a UI fetch is still running
            print("another ingest is running; nothing to do")
            return 0
        try:
            use_case = di.build_ingest(args.engine, args.model)
            report = use_case.execute(args.since, dry_run=args.dry_run,
                                      retry_failed=args.retry_failed)
        except di.GoogleAuthError:
            _print_sign_in_needed_quietly()  # still tell which accounts to reconnect
            raise
        for line in report.lines:  # never the transcript text
            print(_ingest_row(line))
        print(wh.ingest_summary(report))
        _print_sign_in_needed()
    return 1 if report.failed else 0


def _remind(args: argparse.Namespace) -> int:
    run = di.run_reminders(test_digest=args.test_digest)
    print(f"digest: {run.digest}")
    for subject in run.briefs:
        print(f"brief: {subject}")
    for problem in run.problems:
        print(f"warning: {problem}", file=sys.stderr)
    return 1 if run.digest == "error" or any(
        p.startswith(("brief:", "No Gmail", "Reconnect")) for p in run.problems) else 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "run":
            return _run(args)
        if args.command == "eval":
            return _eval(args)
        if args.command == "ingest":
            return _ingest(args)
        if args.command == "remind":
            return _remind(args)
        return _tracker_list(args)
    except di.GoogleAuthError as e:  # setup problem: message only, distinct exit code
        print(f"error: {e}", file=sys.stderr)
        return EXIT_AUTH
    except Exception as e:  # a CLI reports errors; it never dumps a traceback
        print(f"error: {e}", file=sys.stderr)
        return 1
