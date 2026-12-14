"""Command-line entry point: parses arguments and prints results."""
import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path

from standup_copilot.domain.entities.eval_case import CaseResult
from standup_copilot.domain.entities.ingest_report import IngestLine
from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.domain.entities.brief import FLAG_LABELS, StandupBrief
from standup_copilot.domain.entities.health import STATUS_LABELS, TodayView
from standup_copilot.domain.entities.project import ProjectAssignment
from standup_copilot.domain.entities.research import ResearchReport
from standup_copilot.domain.rules.health import explain
from standup_copilot.domain.rules.reminders import meeting_title
from standup_copilot.domain.usecases.prepare_brief import DEFAULT_BRIEF_STEPS
from standup_copilot.domain.repositories.agent_engine import AgentRequest
from standup_copilot.domain.repositories.research_engine import ResearchRequest
from standup_copilot.domain.rules.meetings import is_valid_slug
from standup_copilot.presentation import di, paths
from standup_copilot.presentation import web_helpers as wh
from standup_copilot.presentation.ingest_lock import ingest_lock
from standup_copilot.presentation.eval_results import (
    RESULTS_DIR,
    category_lines,
    dimension_lines,
    trajectory_lines,
    research_summary_line,
    summary_line,
    write_research_results,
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
    ev.add_argument("--disable-tool", action="append", default=[], metavar="TOOL",
                    help="weaken the agent on purpose (search_tracker, list_open_items, "
                         "resolve_date); repeatable")
    ev.add_argument("--final", action="store_true",
                    help="allow running a frozen held-out set (folder with HELDOUT.md)")

    ask = sub.add_parser("ask", help="research a question across archived meetings")
    ask.add_argument("question")
    ask.add_argument("--model", default=None, help="model override (default: OPENAI_MODEL)")
    ask.add_argument("--max-steps", type=int, default=20)
    ask.add_argument("--json", action="store_true", help="print the report as JSON")

    brief = sub.add_parser("brief", help="pre-standup brief: slipped dates, reversed "
                           "decisions, unowned work, repeat promises")
    brief.add_argument("slug", help="meeting series, e.g. acme-standup")
    brief.add_argument("--date", type=date.fromisoformat, default=None,
                       help="brief as of this day (default: today)")
    brief.add_argument("--model", default=None, help="model override (default: OPENAI_MODEL)")
    brief.add_argument("--max-steps", type=int, default=DEFAULT_BRIEF_STEPS)
    brief.add_argument("--json", action="store_true", help="print the brief as JSON")

    today = sub.add_parser("today", help="project health, worst first, and what needs you today")
    today.add_argument("--date", type=date.fromisoformat, default=None,
                       help="as of this day (default: today)")

    sub.add_parser("harness-report", help="what the harness did in real runs (from traces)")

    rp = sub.add_parser("eval-report", help="markdown summary over repeated eval runs")
    rp.add_argument("files", nargs="+", type=Path)
    rp.add_argument("--title", default="Eval report")
    rp.add_argument("--cases-from", type=Path, default=None,
                    help="only the cases present in this results file (like-for-like)")

    rs = sub.add_parser("eval-rescore", help="recompute dimension scores of saved runs from "
                        "their traces (after a scorer fix), without re-running the agent")
    rs.add_argument("files", nargs="+", type=Path)
    rs.add_argument("--suite", type=Path, default=Path("evals/research/acme-suite.json"),
                    help="research suite, for research results files")

    js = sub.add_parser("judge-sheet", help="build the blind labelling sheet for the LLM judge")
    js.add_argument("--extraction", nargs="+", type=Path, default=None,
                    help="extraction results files (default: the baseline runs)")
    js.add_argument("--research", nargs="+", type=Path, default=None,
                    help="research results files (default: the baseline runs)")
    js.add_argument("--size", type=int, default=20)
    js.add_argument("--seed", type=int, default=7,
                    help="which claims and corruptions (a new seed = a fresh blind sheet)")
    js.add_argument("--force", action="store_true", help="overwrite a sheet that has labels")
    jr = sub.add_parser("judge-run", help="let the LLM judge label the sheet")
    jr.add_argument("--model", default=None, help="model override (default: OPENAI_MODEL)")
    sub.add_parser("judge-agreement", help="how often the judge agrees with your labels")

    rv = sub.add_parser("review", help="confirm or reject an item the agent says is done")
    rv.add_argument("series", help="meeting series slug, e.g. acme-standup")
    rv.add_argument("item_id", type=int)
    answer = rv.add_mutually_exclusive_group(required=True)
    answer.add_argument("--yes", action="store_true", help="it is done: close it")
    answer.add_argument("--no", action="store_true", help="not done: keep it open")

    proj = sub.add_parser("projects", help="which project each meeting series belongs to")
    proj_sub = proj.add_subparsers(dest="projects_command", required=True)
    proj_sub.add_parser("list", help="show every meeting series and its project")
    sug = proj_sub.add_parser("suggest", help="let the AI place series that aren't sorted yet")
    sug.add_argument("--all", action="store_true",
                     help="also redo suggestions you haven't confirmed")
    sug.add_argument("--model", default=None, help="model override (default: OPENAI_MODEL)")
    put = proj_sub.add_parser("set", help="confirm a series' project yourself")
    put.add_argument("series", help="meeting series slug, e.g. acme-standup")
    which = put.add_mutually_exclusive_group(required=True)
    which.add_argument("--project", help="project name, e.g. Acme")
    which.add_argument("--none", action="store_true", help="not a project (1:1, general)")

    rev = sub.add_parser("eval-research", help="run the research eval suite")
    rev.add_argument("--suite", type=Path, default=Path("evals/research/acme-suite.json"))
    rev.add_argument("--model", default=None, help="model override (default: OPENAI_MODEL)")
    rev.add_argument("--only", nargs="+", default=None, metavar="ID")
    rev.add_argument("--out", type=Path, default=Path("evals/results/research"))
    rev.add_argument("--final", action="store_true",
                     help="allow running a frozen held-out suite (folder with HELDOUT.md)")

    arc = sub.add_parser("archive", help="the meeting archive the research agent reads")
    arc_sub = arc.add_subparsers(dest="archive_command", required=True)
    imp = arc_sub.add_parser("import", help="archive a folder of YYYY-MM-DD*.txt transcripts")
    imp.add_argument("directory", type=Path)
    imp.add_argument("--slug", required=True, help="meeting series slug, e.g. acme-standup")
    imp.add_argument("--title", default=None)
    arc_sub.add_parser("list", help="list archived meetings")
    arc_sub.add_parser("backfill", help="archive meetings ingest already processed "
                                        "(re-reads their notes Docs, read-only)")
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


HELDOUT_MARKER = "HELDOUT.md"


def _eval(args: argparse.Namespace) -> int:
    if (Path(args.cases) / HELDOUT_MARKER).is_file() and not args.final:
        print(f"error: {args.cases} is the frozen held-out set; it is run once, at the end. "
              "Pass --final to run it (see HELDOUT.md).", file=sys.stderr)
        return 2
    suite_runner = di.build_eval_suite(args.engine, args.model, cases_root=args.cases,
                                       disabled_tools=frozenset(args.disable_tool))
    model = di.resolve_model_name(args.model)
    started = datetime.now()
    suite = suite_runner.execute(args.engine, model, args.only, on_case_start=_progress)
    finished = datetime.now()
    if not suite.results:
        raise ValueError(f"no eval cases found in {args.cases}")
    path = write_results(suite, args.out, started, finished)
    print(_table(suite.results))
    print(summary_line(suite))
    print("\n".join(category_lines(suite.results)))
    print("\n".join(dimension_lines(suite.results) + trajectory_lines(suite.results)))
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
    if not args.dry_run:
        _sort_new_meetings()
    return 1 if report.failed else 0


def _sort_new_meetings() -> None:
    """Best effort: suggest projects for new meeting series; never fails the ingest."""
    try:
        if not di.unsorted_series():
            return
        report = di.suggest_projects(only_new=True)
    except Exception as e:  # noqa: BLE001
        print(f"warning: could not sort new meetings into projects: {e}", file=sys.stderr)
        return
    for a in report.suggested:
        print(f"project suggestion: {a.series} -> {a.project or 'not a project'} "
              "(confirm with `projects set` or in Settings)")


def _remind(args: argparse.Namespace) -> int:
    run = di.run_reminders(test_digest=args.test_digest)
    print(f"digest: {run.digest}")
    for subject in run.briefs:
        print(f"brief: {subject}")
    for problem in run.problems:
        print(f"warning: {problem}", file=sys.stderr)
    return 1 if run.digest == "error" or any(
        p.startswith(("brief:", "No Gmail", "Reconnect")) for p in run.problems) else 0


def format_report(report: ResearchReport) -> str:
    out = [f"Q: {report.question}", "", report.answer, ""]
    if report.no_record:
        out.append("(no record in the archived meetings)")
    if report.findings:
        out.append("Evidence:")
        for n, finding in enumerate(report.findings, start=1):
            out.append(f"  {n}. {finding.claim}")
            for c in finding.citations:
                out.append(f'       [{c.meeting_id} L{c.line}] "{c.quote}"')
    if report.open_questions:
        out.append("")
        out.append("Open questions:")
        out.extend(f"  - {q}" for q in report.open_questions)
    return "\n".join(out)


def format_brief(brief: StandupBrief, slug: str, day: date) -> str:
    out = [f"Pre-standup brief: {slug}, {day.isoformat()}", "", brief.answer, ""]
    if brief.no_record:
        out.append("(nothing to flag)")
    for n, flag in enumerate(brief.findings, start=1):
        out.append(f"  {n}. [{FLAG_LABELS[flag.kind]}] {flag.claim}")
        for c in flag.citations:
            out.append(f'       [{c.meeting_id} L{c.line}] "{c.quote}"')
    if brief.open_questions:
        out.append("")
        out.append("Ask at the standup:")
        out.extend(f"  - {q}" for q in brief.open_questions)
    return "\n".join(out)


def _brief(args: argparse.Namespace) -> int:
    day = args.date or date.today()
    print("preparing brief...", file=sys.stderr, flush=True)
    result = di.build_brief(args.model).execute(args.slug, day, args.max_steps)
    if result.report is not None:
        print(result.report.model_dump_json(indent=2) if args.json
              else format_brief(result.report, args.slug, day))
    print(f"trace: {json.dumps(result.trace_summary)} steps={result.steps}", file=sys.stderr)
    print(f"trace file: {result.trace_location}", file=sys.stderr)
    if result.error is not None:
        print(f"error: {result.error}", file=sys.stderr)
        return 1
    return 0


def _ask(args: argparse.Namespace) -> int:
    use_case = di.build_research(args.model)
    print("researching...", file=sys.stderr, flush=True)
    result = use_case.execute(ResearchRequest(args.question, date.today(), args.max_steps))
    if result.report is not None:
        print(result.report.model_dump_json(indent=2) if args.json
              else format_report(result.report))
    print(f"trace: {json.dumps(result.trace_summary)} steps={result.steps}", file=sys.stderr)
    print(f"trace file: {result.trace_location}", file=sys.stderr)
    if result.error is not None:
        print(f"error: {result.error}", file=sys.stderr)
        return 1
    return 0


def _eval_research(args: argparse.Namespace) -> int:
    if (Path(args.suite).parent / HELDOUT_MARKER).is_file() and not args.final:
        print(f"error: {args.suite} is the frozen held-out set; it is run once, at the end. "
              "Pass --final to run it (see HELDOUT.md).", file=sys.stderr)
        return 2
    runner, cases = di.build_research_evals(args.suite, args.model, args.only)
    model = di.resolve_model_name(args.model)
    started = datetime.now()
    suite = runner.execute(cases, model, on_case_start=_progress)
    path = write_research_results(suite, args.out, started, datetime.now())
    rows = [["case", "verdict", "checks", "steps", "calls m/t", "tokens in/out", "latency",
             "first reason"]]
    for r in suite.results:
        reason = (r.reasons[0] if r.reasons else "")[:REASON_WIDTH]
        rows.append([r.case_id, r.verdict, f"{r.checks_passed}/{r.checks_total}", str(r.steps),
                     f"{_cell(r.model_calls)}/{_cell(r.tool_calls)}",
                     f"{_cell(r.tokens_in)}/{_cell(r.tokens_out)}",
                     "-" if r.latency_ms is None else f"{r.latency_ms}ms", reason])
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    lines = [" | ".join(c.ljust(w) for c, w in zip(row, widths)).rstrip() for row in rows]
    lines.insert(1, "-+-".join("-" * w for w in widths))
    print("\n".join(lines))
    print(research_summary_line(suite))
    print("\n".join(category_lines(suite.results)))
    print("\n".join(dimension_lines(suite.results) + trajectory_lines(suite.results)))
    print(f"results: {path}")
    return 1 if suite.count("error") else 0


def _archive(args: argparse.Namespace) -> int:
    if args.archive_command == "import":
        ids = di.import_meetings(args.directory, args.slug, args.title)
        for mid in ids:
            print(f"archived {mid}")
        print(f"{len(ids)} meeting(s) archived")
        return 0
    if args.archive_command == "backfill":
        report = di.backfill_archive()
        for mid in report.archived:
            print(f"archived {mid}")
        for problem in report.problems:
            print(f"skipped {problem}", file=sys.stderr)
        print(f"{len(report.archived)} archived, {len(report.already)} already archived, "
              f"{len(report.problems)} skipped")
        return 0
    meetings = di.list_archived()
    for m in meetings:
        print(f"{m.id} | {m.meeting_title} | {m.line_count} lines | {', '.join(m.speakers)}")
    if not meetings:
        print("archive is empty")
    return 0


def _project_name(view: TodayView, series: str) -> str:
    """The project a series belongs to; a series not placed yet shows its own title."""
    name = (view.project_of or {}).get(series)
    return meeting_title(series) if name is None or name == series else name


def format_today(view: TodayView) -> str:
    lines = [f"Today: {view.today:%a %d %b %Y}",
             f"{len(view.projects)} projects, {view.needs_attention} need attention · "
             f"yours: {view.overdue} overdue, {view.open_blockers} open blockers", ""]
    for h in view.projects:
        name = meeting_title(h.project) if h.unsorted else h.project
        notes = [f"{h.open_work} yours open", f"{h.others_open} others'"]
        if h.last_meeting:
            notes.append(f"last met {h.last_meeting:%d %b}")
        if h.early:
            notes.append("early: few meetings")
        if h.unsorted:
            notes.append("not sorted into a project")
        elif h.suggested:
            notes.append("grouping suggested, not confirmed")
        lines.append(f"{h.score:>3}  {STATUS_LABELS[h.status]:<9}  {name}  ({', '.join(notes)})")
        lines.append(f"     {explain(h)}")
    if view.awaiting_ok:
        lines += ["", f"Done? Waiting for your OK ({len(view.awaiting_ok)}) "
                      "- answer with `review SERIES ID --yes|--no`"]
        lines += [f"  - [{e.project} #{e.item.id}] {e.item.summary}: \"{e.item.proposed_close}\""
                  for e in view.awaiting_ok]
    mine = view.mine
    for title, entries in (("Your overdue", mine.overdue), ("Due today", mine.due_today),
                           ("Due next working day", mine.due_soon)):
        if entries:
            lines += ["", f"{title} ({len(entries)})"]
            lines += [f"  - [{_project_name(view, e.project)}] {e.item.summary}"
                      + (f" (due {e.item.due_date})" if e.item.due_date else "")
                      for e in entries]
    if view.other_meetings:
        lines += ["", f"Yours from 1:1s and other meetings ({len(view.other_meetings)})"]
        lines += [f"  - [{meeting_title(e.project)}] {e.item.summary}"
                  for e in view.other_meetings]
    if view.unowned_blockers:
        lines += ["", f"Blockers nobody owns ({len(view.unowned_blockers)})"]
        lines += [f"  - [{_project_name(view, e.project)}] {e.item.summary}"
                  for e in view.unowned_blockers]
    return "\n".join(lines)


def _today(args: argparse.Namespace) -> int:
    names = di.my_names(di.list_accounts(migrate=False))
    if not names:
        print("set your name first: STANDUP_MY_NAMES in .env (or the Settings tab)",
              file=sys.stderr)
        return 1
    view = di.today_view(names, args.date)
    if not view.projects:
        print("no projects yet: run `ingest` first")
        return 0
    print(format_today(view))
    return 0


BASELINE_DIR = Path("evals/results/baseline")


def _judge(args: argparse.Namespace) -> int:
    from standup_copilot.domain.rules.agreement import agreement
    from standup_copilot.domain.usecases.build_judge_set import build_judge_set
    from standup_copilot.presentation import judge_files as jf
    d = jf.JUDGE_DIR
    if args.command == "judge-sheet":
        if (d / jf.SHEET).is_file() and jf.read_sheet(d)[1] and not args.force:
            print("error: the sheet already has your labels; pass --force to rebuild it",
                  file=sys.stderr)
            return 1
        ext_files = args.extraction or sorted((BASELINE_DIR / "extraction").glob("*.json"))
        res_files = args.research or sorted((BASELINE_DIR / "research").glob("*.json"))
        ext, res = di.judge_sources(ext_files, res_files)
        items, key = build_judge_set(ext, res, size=args.size, seed=args.seed)
        path = jf.write_sheet(d, items, key)
        print(f"{len(items)} claims written to {path}. Fill 'your_label' with S (supported) "
              f"or U (unsupported), using the rubric in EVALS.md. Don't open {jf.KEY} until "
              "you're done.")
        return 0
    items, human = jf.read_sheet(d)
    if args.command == "judge-run":
        verdicts = di.run_judge(items, args.model)
        jf.write_verdicts(d, verdicts)
        print(f"{len(verdicts)} verdicts: "
              f"{sum(v.label == 'unsupported' for v in verdicts)} unsupported")
        return 0
    judged, key = jf.read_verdicts(d), jf.read_key(d)
    ids = [i.id for i in items if i.id in human and i.id in judged]
    if not ids:
        print("error: no item has both your label and the judge's", file=sys.stderr)
        return 1
    a = agreement([(human[i], judged[i]) for i in ids])
    corrupted = [i for i in ids if key.get(i)]
    caught_h = sum(human[i] == "unsupported" for i in corrupted)
    caught_j = sum(judged[i] == "unsupported" for i in corrupted)
    kappa = "undefined" if a.kappa is None else f"{a.kappa:.2f}"
    lines = [f"labelled by both: {a.n}  agreement: {a.agree}/{a.n} ({a.accuracy:.0%})  "
             f"Cohen's kappa: {kappa}",
             f"judge lenient (said supported, you said unsupported): {a.judge_supported_human_not}",
             f"judge strict (said unsupported, you said supported): {a.judge_unsupported_human_not}",
             f"deliberately corrupted claims caught: you {caught_h}/{len(corrupted)}, "
             f"judge {caught_j}/{len(corrupted)}"]
    disagreements = [i for i in ids if human[i] != judged[i]]
    if disagreements:
        lines.append("disagreements: " + ", ".join(disagreements))
    print("\n".join(lines))
    (d / jf.RESULT).write_text(json.dumps({
        "n": a.n, "agree": a.agree, "accuracy": a.accuracy, "kappa": a.kappa,
        "judge_lenient": a.judge_supported_human_not,
        "judge_strict": a.judge_unsupported_human_not,
        "corrupted": len(corrupted), "caught_by_human": caught_h, "caught_by_judge": caught_j,
        "disagreements": disagreements}, indent=2) + "\n")
    return 0


def format_harness(report) -> str:
    """Markdown tables, ready to paste into the README."""
    out = ["| | " + " | ".join(p.label for p in report.periods) + " |",
           "|---|" + "---|" * len(report.periods)]
    rows = [("traced runs", "runs"), ("lost to a gateway outage", "lost_to_outage"),
            ("retries fired", "retries_fired"), ("runs saved by a retry", "recovered_by_retry"),
            ("stopped by the cost cap", "capped_by_cost"),
            ("stopped by the step limit", "capped_by_steps"),
            ("submissions rejected by the validators", "rejected_submits"),
            ("of which invented quotes", "invented_quotes"),
            ("runs that gave up (nothing saved)", "gave_up")]
    for label, attr in rows:
        out.append(f"| {label} | " + " | ".join(str(getattr(p, attr)) for p in report.periods)
                   + " |")
    out.append("| accepted on the first try | "
               + " | ".join(f"{p.first_try_rate:.0%}" for p in report.periods) + " |")
    out += ["", "| agent | runs | avg cost | max cost | cap | input share | first-call share |",
            "|---|---|---|---|---|---|---|"]
    for c in report.costs:
        cap = f"${c.cap:.2f}" if c.cap is not None else "-"
        out.append(f"| {c.agent} | {c.runs} | ${c.mean_cost:.3f} | ${c.max_cost:.3f} | {cap} | "
                   f"{c.input_share:.0%} | {c.first_call_share:.0%} |")
    return "\n".join(out)


def format_projects(assignments: dict, series: list[str]) -> str:
    lines = []
    for slug in series:
        a = assignments.get(slug)
        if a is None:
            lines.append(f"{slug} -> (not sorted)")
            continue
        where = a.project or "not a project"
        state = "confirmed" if a.confirmed else "suggested"
        why = f"  ({a.reason})" if a.reason and not a.confirmed else ""
        lines.append(f"{slug} -> {where} [{state}]{why}")
    return "\n".join(lines)


def _projects(args: argparse.Namespace) -> int:
    if args.projects_command == "suggest":
        report = di.suggest_projects(only_new=not args.all, model=args.model)
        for a in report.suggested:
            print(f"{a.series} -> {a.project or 'not a project'}  ({a.reason})")
        for slug in report.skipped:
            print(f"{slug}: no suggestion", file=sys.stderr)
        if not report.suggested and not report.skipped:
            print("nothing to sort")
        return 0
    if args.projects_command == "set":
        if not is_valid_slug(args.series):
            print(f"error: invalid meeting series '{args.series}'", file=sys.stderr)
            return 1
        saved = di.load_projects()
        saved[args.series] = ProjectAssignment(
            series=args.series, project=None if args.none else args.project, confirmed=True)
        di.save_projects(saved)
        print(format_projects(saved, [args.series]))
        return 0
    print(format_projects(di.load_projects(), sorted(di.load_all_items())))
    return 0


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
        if args.command == "ask":
            return _ask(args)
        if args.command == "brief":
            return _brief(args)
        if args.command == "today":
            return _today(args)
        if args.command == "projects":
            return _projects(args)
        if args.command == "eval-report":
            from standup_copilot.presentation.eval_report import report_markdown, summarize
            only = None
            if args.cases_from:
                only = {r["case_id"] for r in json.loads(args.cases_from.read_text())["results"]}
            print(report_markdown(args.title, summarize(args.files, None, only)))
            return 0
        if args.command == "eval-rescore":
            for f in args.files:
                research = json.loads(Path(f).read_text()).get("engine") == "research"
                n = di.rescore_research_results(f, args.suite) if research else di.rescore_results(f)
                print(f"{f}: {n} case(s) rescored")
            return 0
        if args.command in ("judge-sheet", "judge-run", "judge-agreement"):
            return _judge(args)
        if args.command == "harness-report":
            print(format_harness(di.harness_report()))
            return 0
        if args.command == "review":
            di.review_close(args.series, args.item_id, accept=args.yes)
            print(f"{args.series} #{args.item_id}: {'closed' if args.yes else 'kept open'}")
            return 0
        if args.command == "eval-research":
            return _eval_research(args)
        if args.command == "archive":
            return _archive(args)
        return _tracker_list(args)
    except di.GoogleAuthError as e:  # setup problem: message only, distinct exit code
        print(f"error: {e}", file=sys.stderr)
        return EXIT_AUTH
    except Exception as e:  # a CLI reports errors; it never dumps a traceback
        print(f"error: {e}", file=sys.stderr)
        return 1
