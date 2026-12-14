"""Composition root: the only module that builds data-layer classes."""
import json
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from pathlib import Path

from dotenv import load_dotenv

from standup_copilot.data.agents.langgraph_engine import LangGraphEngine
from standup_copilot.data.agents.raw_loop_engine import RawLoopEngine, ToolMode
from standup_copilot.data.agents.research_engine import RawResearchEngine
from standup_copilot.data.datasources.chat_model import make_chat_model
from standup_copilot.data.datasources.llm_client import (
    make_openai_client,
    model_name,
    ping_gateway,
)
from standup_copilot.data.google.account_connector import (
    ConnectError,
    GoogleAccountConnector,
)
from standup_copilot.data.google.calendar_source import (
    GoogleCalendarSource,
    MultiCalendarSource,
)
from standup_copilot.data.google.credentials import (
    REMINDER_SCOPES,
    SCOPES,
    GoogleAuthError,
    load_google_credentials,
    revoke_token,
    run_flow,
    token_has_scopes,
)
from standup_copilot.data.google.gmail_notifier import GmailNotifier
from standup_copilot.data.google.file_account_store import FileAccountStore
from standup_copilot.data.google.legacy_migration import LegacyMigration
from standup_copilot.data.google.multi_account_source import MultiAccountTranscriptSource
from standup_copilot.data.google.docs_transcript_reader import GoogleDocsTranscriptReader
from standup_copilot.data.google.gmail_gemini_source import GmailGeminiNotesSource
from standup_copilot.data.google.services import (
    build_calendar_service,
    build_docs_service,
    build_gmail_service,
    profile_email,
)
from standup_copilot.data.repositories.file_eval_case_source import FileEvalCaseSource
from standup_copilot.data.repositories.file_research_suite import load_research_suite
from standup_copilot.data.repositories.dotenv_settings_store import DotenvSettingsStore
from standup_copilot.data.repositories.jsonl_tracer import JsonlTracer
from standup_copilot.data.repositories.sqlite_ingest_ledger import SqliteIngestLedger
from standup_copilot.data.repositories.sqlite_meeting_archive import SqliteMeetingArchive
from standup_copilot.data.repositories.sqlite_reminder_log import SqliteReminderLog
from standup_copilot.data.repositories.sqlite_tracker_repository import (
    SqliteTrackerRepository,
)
from standup_copilot.domain.entities.account import Account
from standup_copilot.domain.entities.meeting_record import MeetingRecord, MeetingSummary
from standup_copilot.domain.repositories.agent_engine import AgentEngine
from standup_copilot.domain.repositories.research_engine import ResearchRequest
from standup_copilot.domain.repositories.tracer import Tracer
from standup_copilot.domain.repositories.tracker_repository import (
    TrackerReader,
    TrackerRepository,
)
from standup_copilot.domain.entities.eval_case import EvalCase
from standup_copilot.domain.usecases.archive_meeting import ArchivingRun
from standup_copilot.domain.usecases.backfill_archive import BackfillArchive, BackfillReport
from standup_copilot.domain.usecases.disconnect_account import DisconnectAccount
from standup_copilot.domain.usecases.edit_item import EditItem, ItemState
from standup_copilot.domain.usecases.grade_extraction import GradeExtraction
from standup_copilot.domain.rules.meetings import is_valid_slug, resolve_meeting
from standup_copilot.domain.usecases.ingest_transcripts import IngestTranscripts
from standup_copilot.domain.usecases.list_items import ListItems
from standup_copilot.domain.usecases.process_transcript import ProcessTranscript
from standup_copilot.domain.usecases.report_validator import ReportValidator
from standup_copilot.domain.usecases.grade_research import GradeResearch
from standup_copilot.domain.usecases.research_question import ResearchQuestion
from standup_copilot.domain.usecases.prepare_brief import PrepareBrief
from standup_copilot.domain.usecases.build_trust_report import BuildTrustReport
from standup_copilot.domain.entities.trust import TrustReport
from standup_copilot.domain.entities.pricing import Pricing, pricing_for
from standup_copilot.domain.usecases.build_harness_report import BuildHarnessReport, HarnessReport
from standup_copilot.domain.usecases.review_close import ReviewClose
from standup_copilot.data.repositories.jsonl_feedback_log import JsonlFeedbackLog
from standup_copilot.domain.entities.health import TodayView
from standup_copilot.domain.usecases.build_today import BuildToday
from standup_copilot.domain.entities.project import ProjectAssignment, SeriesSample
from standup_copilot.domain.usecases.suggest_projects import SuggestProjects, SuggestReport
from standup_copilot.data.agents.llm_project_suggester import LlmProjectSuggester
from standup_copilot.data.repositories.json_project_store import JsonProjectStore
from standup_copilot.data.repositories.file_eval_history import FileEvalHistory
from standup_copilot.data.repositories.jsonl_run_log import JsonlRunLog
from standup_copilot.data.repositories.jsonl_trace_reader import JsonlTraceReader
from standup_copilot.data.agents.llm_claim_judge import LlmClaimJudge
from standup_copilot.domain.entities.judge import JudgeItem, JudgeVerdict
from standup_copilot.domain.usecases.build_judge_set import ExtractionSource, ResearchSource
from standup_copilot.domain.entities.brief import StandupBrief
from standup_copilot.domain.entities.research import ResearchReport
from standup_copilot.domain.usecases.run_research_evals import RunResearchEvals
from standup_copilot.domain.usecases.research_tools import (
    ListMeetingsTool,
    ReadMeetingTool,
    SearchMeetingsTool,
)
from standup_copilot.domain.usecases.run_eval_suite import RunEvalSuite
from standup_copilot.domain.usecases.send_reminders import SendBriefs, SendDigest
from standup_copilot.domain.usecases.submission_validator import SubmissionValidator
from standup_copilot.domain.usecases.toolbox import Toolbox
from standup_copilot.domain.usecases.tools import (
    ListOpenItemsTool,
    ResolveDateTool,
    SearchTrackerTool,
)

from standup_copilot.presentation import paths
from standup_copilot.presentation.meeting_aliases import load_or_create_aliases
from standup_copilot.presentation.web_helpers import names_from_emails

__all__ = ["GoogleAuthError", "ConnectError"]  # re-exported so the CLI never imports the data layer

CONFIG_DIR = Path("~/.config/standup_copilot")
ACCOUNTS_DIR = CONFIG_DIR / "accounts"  # env override: STANDUP_ACCOUNTS_DIR
DEFAULT_ENGINE = "langgraph"
# Settings the page can save to .env. The API key is write-only from the page.
GATEWAY_URL, GATEWAY_KEY, GATEWAY_MODEL = "OPENAI_BASE_URL", "OPENAI_API_KEY", "OPENAI_MODEL"
ENGINE_SETTING, TITLE_FILTER_SETTING = "STANDUP_ENGINE", "INGEST_TITLE_FILTER"
MY_NAMES_SETTING = "STANDUP_MY_NAMES"  # how the owner appears in notes, comma-separated
REMINDER_TO, DIGEST_TIME = "STANDUP_REMINDER_TO", "STANDUP_DIGEST_TIME"
DIGEST_ON, BRIEF_ON = "STANDUP_DIGEST", "STANDUP_BRIEF"  # "on" / "off"
SETTING_NAMES = (GATEWAY_URL, GATEWAY_KEY, GATEWAY_MODEL, ENGINE_SETTING,
                 TITLE_FILTER_SETTING, MY_NAMES_SETTING,
                 REMINDER_TO, DIGEST_TIME, DIGEST_ON, BRIEF_ON)
DEFAULT_DIGEST_TIME = "09:30"
PAGE_URL = "http://localhost:8501"

# An engine factory takes the optional --model override (None = OPENAI_MODEL).
EngineFactory = Callable[[str | None], AgentEngine]
# Called with (kind, name, input) for every traced research step (live progress).
StepCallback = Callable[[str, str, object], None]


PRICE_IN, PRICE_OUT = "STANDUP_PRICE_IN_PER_MTOK", "STANDUP_PRICE_OUT_PER_MTOK"
# Per-run cost caps, each just above that agent's most expensive real run at Sonnet
# list price ($2/$10; traces to Dec 14): extraction max $0.23 · Ask max $0.22 · brief
# max $0.43. Lower would cut real runs off mid-way (a capped ingest is retried, then
# skipped: data lost). (Until Dec 14 these were 0.40/0.40/0.75, set at the wrong price.)
DEFAULT_COST_CAPS = {"extraction": 0.30, "research": 0.30, "brief": 0.50}


def pricing(model: str | None = None) -> Pricing:
    """List prices for the notional cost (USD per million tokens), for ``model`` (default:
    OPENAI_MODEL). .env overrides win; an unknown model falls back to the Sonnet price."""
    load_dotenv()
    default = pricing_for(model or model_name()) or Pricing()
    return Pricing(float(os.getenv(PRICE_IN) or default.in_per_mtok),
                   float(os.getenv(PRICE_OUT) or default.out_per_mtok))


def cost_cap_setting(agent: str) -> str:
    return f"STANDUP_MAX_COST_{agent.upper()}_USD"


def max_run_cost(agent: str) -> float | None:
    """The per-run cost cap for one agent (USD); ``off`` in .env disables it."""
    default = DEFAULT_COST_CAPS[agent]  # KeyError: an agent without a cap is a bug
    load_dotenv()
    raw = (os.getenv(cost_cap_setting(agent)) or "").strip()
    if raw.casefold() == "off":
        return None
    return float(raw) if raw else default


def _tracer(name: str, trace_dir: Path) -> JsonlTracer:
    return JsonlTracer(name, directory=trace_dir, pricing=pricing())


def _tool_mode() -> ToolMode:
    mode = os.getenv("TOOL_MODE", "native")
    if mode == "native" or mode == "text":
        return mode
    raise ValueError(f"unknown TOOL_MODE '{mode}' (valid: native, text)")


def _raw_engine(model: str | None) -> AgentEngine:
    mode = _tool_mode()  # validate before building a client
    return RawLoopEngine(make_openai_client(), model or model_name(), mode,
                         max_cost_usd=max_run_cost("extraction"))


def _langgraph_engine(model: str | None) -> AgentEngine:
    """Native tool calls only: TOOL_MODE does not apply to this engine."""
    return LangGraphEngine(make_chat_model(model), model or model_name(),
                           max_cost_usd=max_run_cost("extraction"))


# Engine registry: adding an engine means adding one entry here.
ENGINES: dict[str, EngineFactory] = {"raw": _raw_engine, "langgraph": _langgraph_engine}


def _engine(engine_name: str, model: str | None) -> AgentEngine:
    factory = ENGINES.get(engine_name)
    if factory is None:
        valid = ", ".join(sorted(ENGINES))
        raise ValueError(f"unknown engine '{engine_name}' (valid: {valid})")
    return factory(model)


EXTRACTION_TOOL_NAMES = ("search_tracker", "list_open_items", "resolve_date")


def _wire(
    engine: AgentEngine, repo: TrackerRepository, engine_name: str, trace_dir: Path,
    confirm_closes: bool = False, disabled_tools: frozenset[str] = frozenset(),
) -> ProcessTranscript:
    """``disabled_tools``: only for evals that deliberately weaken the agent."""
    tools = [SearchTrackerTool(repo), ListOpenItemsTool(repo), ResolveDateTool()]
    toolbox = Toolbox([t for t in tools if t.name not in disabled_tools])
    validator = SubmissionValidator(repo)
    tracer = _tracer(engine_name, trace_dir)
    return ProcessTranscript(engine, toolbox, validator, repo, repo, tracer,
                             confirm_closes=confirm_closes)


def build_process_transcript(
    db_path: Path,
    engine_name: str,
    model: str | None,
    trace_dir: Path = Path("traces"),
    confirm_closes: bool = False,
) -> tuple[ProcessTranscript, TrackerRepository]:
    """``confirm_closes``: the agent proposes closes instead of making them (real
    ingests); evals and `run` leave it off to grade the agent's own decision."""
    load_dotenv()  # override=False: an already-set environment variable wins
    engine = _engine(engine_name, model)
    repo = SqliteTrackerRepository(db_path)
    return _wire(engine, repo, engine_name, trace_dir, confirm_closes), repo


def resolve_model_name(model: str | None) -> str:
    """The model an engine will actually use: the override, else OPENAI_MODEL."""
    load_dotenv()
    return model or model_name()


def build_eval_suite(
    engine_name: str,
    model: str | None,
    cases_root: Path = Path("evals/cases"),
    work_dir: Path = Path("data_store/evals"),
    trace_dir: Path = Path("traces"),
    disabled_tools: frozenset[str] = frozenset(),
) -> RunEvalSuite:
    unknown = set(disabled_tools) - set(EXTRACTION_TOOL_NAMES)
    if unknown:
        raise ValueError(f"unknown tool(s) to disable: {', '.join(sorted(unknown))} "
                         f"(valid: {', '.join(EXTRACTION_TOOL_NAMES)})")
    load_dotenv()
    engine = _engine(engine_name, model)  # built once: engines are stateless per run
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    def make_run(case: EvalCase) -> tuple[ProcessTranscript, TrackerReader]:
        db_path = work_dir / f"{engine_name}-{case.id}.db"
        db_path.unlink(missing_ok=True)  # every case starts from a brand-new tracker
        repo = SqliteTrackerRepository(db_path)
        repo.seed(case.seed)
        return _wire(engine, repo, engine_name, trace_dir,
                     disabled_tools=frozenset(disabled_tools)), repo

    return RunEvalSuite(FileEvalCaseSource(cases_root), make_run, GradeExtraction(),
                        JsonlTraceReader())


# ---------- research ----------

def build_research(
    model: str | None = None,
    archive_path: Path | None = None,
    trace_dir: Path | None = None,
    on_step: StepCallback | None = None,
) -> ResearchQuestion:
    """The research agent over the meeting archive (hand-rolled loop; TOOL_MODE applies)."""
    load_dotenv()
    _tool_mode()  # validate before building a client
    archive = SqliteMeetingArchive(archive_path or paths.archive_path())
    return _research_use_case(archive, model, trace_dir or paths.trace_dir(), on_step)


def build_brief(
    model: str | None = None,
    archive_path: Path | None = None,
    trace_dir: Path | None = None,
    on_step: StepCallback | None = None,
) -> PrepareBrief:
    """The pre-standup brief: the research agent with the brief's flag rules."""
    load_dotenv()
    _tool_mode()
    archive = SqliteMeetingArchive(archive_path or paths.archive_path())
    return PrepareBrief(_research_use_case(archive, model, trace_dir or paths.trace_dir(),
                                           on_step, StandupBrief, "brief"))


def trust_report(results_dir: Path | None = None,
                 trace_dir: Path | None = None) -> TrustReport:
    """Eval scores over time and what the output guards caught, for the Trust page."""
    return BuildTrustReport(FileEvalHistory(results_dir or paths.eval_results_dir()),
                            JsonlRunLog(trace_dir or paths.trace_dir()),
                            pricing()).execute()


def today_view(my_names: list[str], today: date | None = None,
               meetings_dir: Path | None = None) -> TodayView:
    """My work per project (worst first), and what needs me today."""
    items = load_all_items(meetings_dir)
    try:
        dates = meeting_dates()
    except Exception:  # no ledger yet: nothing can be stuck
        dates = {}
    return BuildToday().execute(items, dates, my_names, today or date.today(),
                                load_projects())


def load_projects() -> dict[str, ProjectAssignment]:
    return JsonProjectStore(paths.projects_path()).load()


def save_projects(assignments: dict[str, ProjectAssignment]) -> None:
    JsonProjectStore(paths.projects_path()).save(assignments)


OPENING_LINES = 30


def _series_samples(series: list[str], items: dict[str, list],
                    archive_path: Path | None) -> list[SeriesSample]:
    archive = SqliteMeetingArchive(archive_path or paths.archive_path())
    samples = []
    for slug in series:
        held = archive.list_meetings(slug)
        latest = held[-1] if held else None
        lines = archive.read(latest.id, 1, OPENING_LINES) if latest else None
        samples.append(SeriesSample(
            series=slug,
            title=latest.meeting_title if latest else slug.replace("-", " "),
            opening="\n".join(ln.text for ln in lines or []),
            items=tuple(i.summary for i in items.get(slug, [])[:6])))
    return samples


def unsorted_series() -> list[str]:
    """Meeting series with no project assignment yet (new since the last sort)."""
    saved = load_projects()
    return [s for s in sorted(load_all_items()) if s not in saved]


def suggest_projects(only_new: bool = True, model: str | None = None,
                     archive_path: Path | None = None,
                     trace_dir: Path | None = None) -> SuggestReport:
    """Ask the model to place meeting series in projects; never touches confirmed ones."""
    load_dotenv()
    items = load_all_items()
    tracer = _tracer("projects", trace_dir or paths.trace_dir())
    suggester = LlmProjectSuggester(make_openai_client(), resolve_model_name(model), tracer)
    samples = _series_samples(sorted(items), items, archive_path)
    return SuggestProjects(JsonProjectStore(paths.projects_path()), suggester).execute(
        samples, only_new)


HARNESS_FROM = datetime(2026, 12, 10, 23, 0)  # retries, cost caps and outcome logging went in


def harness_report(trace_dir: Path | None = None) -> HarnessReport:
    """What the Week 2 harness did in real runs, read from the traces."""
    def cap(agent: str) -> float | None:
        return max_run_cost(agent) if agent in DEFAULT_COST_CAPS else None

    return BuildHarnessReport(JsonlRunLog(trace_dir or paths.trace_dir()), pricing(), cap,
                              HARNESS_FROM).execute()


def _accepted_submit(trace_location: str | None) -> dict | None:
    for step in reversed(JsonlTraceReader().steps(trace_location or "")):
        if step.kind == "submit" and step.output == "ok" and isinstance(step.input, dict):
            return step.input
    return None


def judge_sources(extraction_results: list[Path], research_results: list[Path],
                  cases_root: Path = Path("evals/cases"),
                  suite_path: Path = Path("evals/research/acme-suite.json")):
    """Real accepted outputs from saved eval runs, with what the judge needs as evidence.
    Research citations get the full cited line (speaker included) and its meeting, not
    just the quoted fragment: a fragment alone can't show who said it."""
    from standup_copilot.domain.entities.meeting_record import split_lines
    cases = {c.id: c for c in FileEvalCaseSource(cases_root).load()}
    corpus = {m.id: split_lines(m.transcript) for m in load_research_suite(suite_path).corpus}

    def full_citation(c: dict) -> dict:
        lines = corpus.get(c.get("meeting_id"), [])
        n = c.get("line") or 0
        text = lines[n - 1] if 0 < n <= len(lines) else c.get("quote", "")
        return {**c, "quote": f"({c.get('meeting_id')}, line {n}) {text}"}
    ext, res = [], []
    for path in extraction_results:
        for r in json.loads(Path(path).read_text())["results"]:
            submit, case = _accepted_submit(r.get("trace_location")), cases.get(r["case_id"])
            if submit and case and submit.get("items"):
                ext.append(ExtractionSource(case.id, case.meeting_date, case.transcript,
                                            submit["items"]))
    for path in research_results:
        for r in json.loads(Path(path).read_text())["results"]:
            submit = _accepted_submit(r.get("trace_location"))
            if submit and submit.get("findings"):
                findings = [{**f, "citations": [full_citation(c) for c in f.get("citations", [])]}
                            for f in submit["findings"]]
                res.append(ResearchSource(r["case_id"], findings))
    return ext, res


def rescore_results(path: Path, cases_root: Path = Path("evals/cases")) -> int:
    """Recompute dimension counts of a saved extraction run from its traces (after a
    scorer fix), without re-running the agent. Tracker checks are kept as recorded: the
    tracker state of that run is gone and the fix doesn't touch them. Returns cases rescored."""
    from dataclasses import asdict
    from standup_copilot.domain.entities.extraction import ExtractedItem
    from standup_copilot.domain.rules.dimensions import score_case
    cases = {c.id: c for c in FileEvalCaseSource(cases_root).load()}
    data = json.loads(Path(path).read_text())
    n = 0
    for r in data["results"]:
        submit, case = _accepted_submit(r.get("trace_location")), cases.get(r["case_id"])
        if not submit or case is None or r["verdict"] == "error":
            continue
        items = [ExtractedItem.model_validate(i) for i in submit.get("items", [])]
        old = r.get("dimensions") or {}
        new = asdict(score_case(case, items, [], passed=r["verdict"] == "pass"))
        new["tracker_checks"] = old.get("tracker_checks", 0)
        new["tracker_right"] = old.get("tracker_right", 0)
        r["dimensions"] = new
        n += 1
    from standup_copilot.presentation.eval_results import _dimensions
    from standup_copilot.domain.entities.eval_case import CaseResult
    data["dimensions"] = _dimensions([CaseResult(**r) for r in data["results"]])
    data["rescored_at"] = datetime.now().isoformat(timespec="seconds")
    Path(path).write_text(json.dumps(data, indent=2) + "\n")
    return n


def rescore_research_results(path: Path, suite_path: Path) -> int:
    """Re-grade a saved research run from its traces (after a label or grader fix),
    without re-running the agent. Returns the number of cases re-graded."""
    from dataclasses import asdict
    from standup_copilot.domain.entities.research import ResearchReport
    from standup_copilot.domain.usecases.grade_research import GradeResearch
    from standup_copilot.domain.usecases.research_question import ResearchResult
    from standup_copilot.presentation.eval_results import _by_category, _dimensions
    from standup_copilot.domain.entities.research_case import ResearchCaseResult
    cases = {c.id: c for c in load_research_suite(suite_path).cases}
    data = json.loads(Path(path).read_text())
    n, out = 0, []
    for r in data["results"]:
        case, submit = cases.get(r["case_id"]), _accepted_submit(r.get("trace_location"))
        if case is not None and submit is not None:
            report = ResearchReport.model_validate({**submit, "question": case.question})
            g = GradeResearch().grade(case, ResearchResult(
                report, r.get("steps", 0), r.get("trace_location") or "", None,
                {k: r.get(k) for k in ("model_calls", "tool_calls", "tokens_in",
                                       "tokens_out", "latency_ms")}))
            g.category, g.trajectory = case.category, r.get("trajectory") or {}
            r = asdict(g) | {"score": g.score}
            n += 1
        out.append(r)
    data["results"] = out
    objs = [ResearchCaseResult(**{k: v for k, v in r.items() if k != "score"}) for r in out]
    data["passed"] = sum(r["verdict"] == "pass" for r in out)
    data["failed"] = sum(r["verdict"] == "fail" for r in out)
    data["pass_rate"] = data["passed"] / len(out) if out else 0.0
    data["by_category"], data["dimensions"] = _by_category(objs), _dimensions(objs)
    data["rescored_at"] = datetime.now().isoformat(timespec="seconds")
    Path(path).write_text(json.dumps(data, indent=2) + "\n")
    return n


def run_judge(items: list[JudgeItem], model: str | None = None,
              trace_dir: Path | None = None) -> list[JudgeVerdict]:
    load_dotenv()
    judge = LlmClaimJudge(make_openai_client(), resolve_model_name(model),
                          _tracer("judge", trace_dir or paths.trace_dir()))
    return [judge.judge(item) for item in items]


def research_request(question: str, max_steps: int = 20) -> ResearchRequest:
    return ResearchRequest(question, date.today(), max_steps)


def meeting_lines(meeting_id: str, start: int, end: int,
                  archive_path: Path | None = None) -> list[tuple[int, str]]:
    """``(line, text)`` pairs of an archived meeting; [] when unknown."""
    archive = SqliteMeetingArchive(archive_path or paths.archive_path())
    try:
        return [(ln.line, ln.text) for ln in archive.read(meeting_id, max(1, start), end) or []]
    finally:
        archive.close()


class _ForwardingTracer(Tracer):
    """Logs to the wrapped tracer, then tells ``on_step`` (whose errors are ignored)."""

    def __init__(self, inner: Tracer, on_step: StepCallback) -> None:
        self._inner, self._on_step = inner, on_step

    def log(self, kind, name, input, output, tokens_in=None, tokens_out=None,
            latency_ms=None, error=None) -> None:
        self._inner.log(kind, name, input, output, tokens_in, tokens_out, latency_ms, error)
        try:
            self._on_step(kind, name, input)
        except Exception:  # noqa: BLE001 -- progress display must never break a run
            pass

    def summary(self) -> dict:
        return self._inner.summary()

    @property
    def location(self) -> str:
        return self._inner.location


def _research_use_case(archive, model: str | None, trace_dir: Path,
                       on_step: StepCallback | None = None,
                       report_type: type[ResearchReport] = ResearchReport,
                       trace_name: str = "research") -> ResearchQuestion:
    engine = RawResearchEngine(make_openai_client(), model or model_name(), _tool_mode(),
                               max_cost_usd=max_run_cost(trace_name))
    toolbox = Toolbox([ListMeetingsTool(archive), SearchMeetingsTool(archive),
                       ReadMeetingTool(archive)])
    tracer: Tracer = _tracer(trace_name, trace_dir)
    if on_step is not None:
        tracer = _ForwardingTracer(tracer, on_step)
    return ResearchQuestion(engine, toolbox, ReportValidator(archive, report_type), tracer)


def build_research_evals(
    suite_path: Path, model: str | None, only: list[str] | None = None,
    work_dir: Path = Path("data_store/evals"), trace_dir: Path = Path("traces"),
    max_steps: int = 20,
):
    """Returns ``(runner, cases)``; the suite's corpus is loaded into a fresh archive."""
    load_dotenv()
    _tool_mode()
    suite = load_research_suite(suite_path, only)
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    db = work_dir / "research-corpus.db"
    db.unlink(missing_ok=True)
    archive = SqliteMeetingArchive(db)
    for record in suite.corpus:
        archive.add(record)
    runner = RunResearchEvals(lambda case: _research_use_case(archive, model, trace_dir),
                              GradeResearch(), suite.today, max_steps, JsonlTraceReader())
    return runner, suite.cases


def backfill_archive(archive_path: Path | None = None,
                     ledger_path: Path | None = None) -> BackfillReport:
    """Archive the transcripts of every meeting ingest already processed, by reading
    their notes Docs again (read-only). Extraction is not re-run."""
    load_dotenv()
    credentials_file = _credentials_file(None)
    store = _account_store(None)
    readers: dict[str, GoogleDocsTranscriptReader] = {}

    def read(key: str, doc_id: str) -> str | None:
        if key not in readers:
            creds = load_google_credentials(credentials_file, store.token_path(key),
                                            interactive=False)
            readers[key] = GoogleDocsTranscriptReader(build_docs_service(creds))
        return readers[key].read(doc_id)

    ledger = SqliteIngestLedger(ledger_path or paths.ledger_path())
    archive = SqliteMeetingArchive(archive_path or paths.archive_path())
    try:
        return BackfillArchive(ledger, archive, read).execute()
    finally:
        archive.close()
        ledger.close()


def import_meetings(directory: Path, meeting_slug: str, meeting_title: str | None = None,
                    archive_path: Path | None = None) -> list[str]:
    """Archive every ``YYYY-MM-DD*.txt`` transcript in ``directory``; returns the ids."""
    if not is_valid_slug(meeting_slug):
        raise ValueError(f"invalid meeting slug '{meeting_slug}' "
                         "(use lowercase letters, digits, '-')")
    files = sorted(Path(directory).glob("*.txt"))
    archive = SqliteMeetingArchive(archive_path or paths.archive_path())
    ids: list[str] = []
    try:
        for f in files:
            try:
                day = date.fromisoformat(f.stem[:10])
            except ValueError:
                continue  # not a dated transcript
            ids.append(archive.add(MeetingRecord(
                meeting_slug=meeting_slug, meeting_title=meeting_title or meeting_slug,
                meeting_date=day, transcript=f.read_text(encoding="utf-8"))))
    finally:
        archive.close()
    if not ids:
        raise ValueError(f"no YYYY-MM-DD*.txt transcripts in {directory}")
    return ids


def list_archived(archive_path: Path | None = None) -> list[MeetingSummary]:
    archive = SqliteMeetingArchive(archive_path or paths.archive_path())
    try:
        return archive.list_meetings()
    finally:
        archive.close()


def build_list_items(db_path: Path) -> ListItems:
    return ListItems(SqliteTrackerRepository(db_path))


def edit_item(meeting_slug: str, item_id: int, owners: list[str], due_date: date | None,
              state: ItemState, meetings_dir: Path | None = None) -> bool:
    """Apply the owner's edit to one item of a meeting's tracker; True if it changed."""
    if not is_valid_slug(meeting_slug):  # the slug becomes a file name: never trust it
        raise ValueError(f"invalid meeting slug '{meeting_slug}'")
    db = Path(meetings_dir or paths.meetings_dir()) / f"{meeting_slug}.db"
    if not db.is_file():
        raise ValueError(f"no tracker for meeting '{meeting_slug}'")
    repo = SqliteTrackerRepository(db)
    try:
        return EditItem(repo, repo, feedback=_feedback_log(), meeting=meeting_slug).execute(
            item_id, owners, due_date, state)
    finally:
        repo.close()


def _feedback_log() -> JsonlFeedbackLog:
    return JsonlFeedbackLog(paths.feedback_log_path())


def review_close(meeting_slug: str, item_id: int, accept: bool,
                 meetings_dir: Path | None = None) -> None:
    """The owner confirms (or rejects) the agent's "this is done" for one item."""
    if not is_valid_slug(meeting_slug):  # the slug becomes a file name: never trust it
        raise ValueError(f"invalid meeting slug '{meeting_slug}'")
    db = Path(meetings_dir or paths.meetings_dir()) / f"{meeting_slug}.db"
    if not db.is_file():
        raise ValueError(f"no tracker for meeting '{meeting_slug}'")
    repo = SqliteTrackerRepository(db)
    try:
        ReviewClose(meeting_slug, repo, repo, _feedback_log()).execute(item_id, accept)
    finally:
        repo.close()


def _env_path(name: str, default: Path) -> Path:
    return Path(os.getenv(name) or default).expanduser()


def _title_filter() -> Callable[[str], bool]:
    """Case-insensitive substring match; INGEST_TITLE_FILTER is comma-separated.
    Unset or no needles: every Gemini notes email is captured."""
    raw = os.getenv(TITLE_FILTER_SETTING) or ""
    needles = [n.strip().casefold() for n in raw.split(",") if n.strip()]
    if not needles:
        return lambda title: True
    return lambda title: any(n in title.casefold() for n in needles)


def _settings_store() -> DotenvSettingsStore:
    return DotenvSettingsStore(paths.env_file())


def load_settings() -> dict[str, str]:
    """Current settings for the page: saved value, else the environment. The API key
    is never returned; ``api_key_set`` says whether one is configured."""
    load_dotenv()
    store = _settings_store()
    values = {n: store.get(n) or os.getenv(n, "") for n in SETTING_NAMES if n != GATEWAY_KEY}
    values["api_key_set"] = "yes" if (store.get(GATEWAY_KEY) or os.getenv(GATEWAY_KEY)) else ""
    return values


def save_settings(values: dict[str, str]) -> None:
    """Persist to .env and apply to this process (load_dotenv never overrides a set
    variable, so the running page would otherwise keep the old values)."""
    unknown = set(values) - set(SETTING_NAMES)
    if unknown:
        raise ValueError(f"unknown settings: {', '.join(sorted(unknown))}")
    engine = values.get(ENGINE_SETTING, "").strip()
    if engine and engine not in ENGINES:
        raise ValueError(f"unknown engine '{engine}'")
    if values.get(DIGEST_TIME, "").strip():
        _parse_time(values[DIGEST_TIME])
    for flag in (DIGEST_ON, BRIEF_ON):
        if values.get(flag, "").strip() not in ("", "on", "off"):
            raise ValueError(f"{flag} must be on or off")
    _settings_store().save(values)
    for name, value in values.items():
        if value.strip():
            os.environ[name] = value.strip()
        else:
            os.environ.pop(name, None)


def default_engine() -> str:
    load_dotenv()
    engine = os.getenv(ENGINE_SETTING, "")
    return engine if engine in ENGINES else DEFAULT_ENGINE


def check_gateway() -> str:
    """Send one tiny request to the configured gateway; returns the model that
    answered. Raises on any failure (the page shows the message)."""
    load_dotenv()
    return ping_gateway(os.getenv(GATEWAY_URL, ""), os.getenv(GATEWAY_KEY, ""), model_name())


def _credentials_file(credentials_file: Path | None) -> Path:
    return credentials_file or _env_path(
        "GOOGLE_CREDENTIALS_FILE", CONFIG_DIR / "credentials.json")


def _account_store(accounts_dir: Path | None) -> FileAccountStore:
    directory = accounts_dir or _env_path("STANDUP_ACCOUNTS_DIR", ACCOUNTS_DIR)
    return FileAccountStore(directory, revoke=revoke_token)


def _migration(
    store: FileAccountStore, ledger: SqliteIngestLedger, credentials_file: Path
) -> LegacyMigration:
    legacy = (CONFIG_DIR / "google_token.json").expanduser()  # GOOGLE_TOKEN_FILE is retired
    return LegacyMigration(legacy, credentials_file, store, ledger, profile_email)


def list_accounts(migrate: bool = True) -> list[Account]:
    """Connected accounts. With ``migrate`` first migrates a legacy token (network
    only if one exists); ``migrate=False`` just reads the store, never the network."""
    load_dotenv()
    store = _account_store(None)
    if migrate:
        ledger = SqliteIngestLedger(paths.ledger_path())
        try:
            _migration(store, ledger, _credentials_file(None)).run()
        finally:
            ledger.close()
    return store.list()


def connect_account(login_hint: str) -> Account:
    """Browser sign-in for one Google account; stores its token."""
    load_dotenv()
    credentials_file = _credentials_file(None)
    store = _account_store(None)
    ledger = SqliteIngestLedger(paths.ledger_path())
    try:
        connector = GoogleAccountConnector(
            credentials_file, store, _migration(store, ledger, credentials_file),
            run_flow, profile_email)
        return connector.connect(login_hint)
    finally:
        ledger.close()


def disconnect_account(key: str) -> int:
    """Revoke and remove an account, forgetting its unfinished ledger rows (so a
    reconnect picks them up again); returns how many were forgotten."""
    load_dotenv()
    store = _account_store(None)
    ledger = SqliteIngestLedger(paths.ledger_path())
    try:
        return DisconnectAccount(store, ledger).execute(key)
    finally:
        ledger.close()


class _ClosingRun:
    """One transcript's run; its tracker connection is closed afterwards, so the
    long-lived Streamlit process never accumulates open SQLite handles."""

    def __init__(self, use_case: ProcessTranscript, repo: SqliteTrackerRepository) -> None:
        self._use_case, self._repo = use_case, repo

    def execute(self, request):
        try:
            return self._use_case.execute(request)
        finally:
            self._repo.close()


def ingest_run_factory(
    meetings_dir: Path, engine_name: str, model: str | None, trace_dir: Path,
    archive_path: Path | None = None,
) -> Callable[[str], ProcessTranscript]:
    archive = SqliteMeetingArchive(archive_path) if archive_path is not None else None

    def make_run(slug: str) -> ProcessTranscript:
        if not is_valid_slug(slug):  # the slug becomes a file name: never trust it
            raise ValueError(f"invalid meeting slug '{slug}'")
        use_case, repo = build_process_transcript(
            meetings_dir / f"{slug}.db", engine_name, model, trace_dir, confirm_closes=True)
        run = _ClosingRun(use_case, repo)
        if archive is not None:  # every processed transcript also feeds research
            return ArchivingRun(run, archive, slug)  # type: ignore[return-value]
        return run  # type: ignore[return-value]

    return make_run


def build_ingest(
    engine_name: str,
    model: str | None,
    *,
    accounts_dir: Path | None = None,
    credentials_file: Path | None = None,
    aliases_file: Path | None = None,
    meetings_dir: Path | None = None,
    ledger_path: Path | None = None,
    trace_dir: Path | None = None,
    archive_path: Path | None = None,
) -> IngestTranscripts:
    load_dotenv()
    credentials_file = _credentials_file(credentials_file)
    aliases_file = aliases_file or CONFIG_DIR.expanduser() / "meeting_aliases.json"
    aliases = load_or_create_aliases(aliases_file)
    _engine(engine_name, model)  # fail fast on a bad engine/model, before any auth
    title_filter = _title_filter()
    meetings_dir = Path(meetings_dir or paths.meetings_dir())
    ledger = SqliteIngestLedger(ledger_path or paths.ledger_path())
    trace_dir = trace_dir or paths.trace_dir()
    store = _account_store(accounts_dir)
    _migration(store, ledger, credentials_file).run()  # prefix bare ids before any ingest

    def make_source(account: Account) -> GmailGeminiNotesSource:
        # Never interactive: a dead token raises GoogleAuthError and is marked per account.
        creds = load_google_credentials(
            credentials_file, store.token_path(account.key), interactive=False)
        # The source applies the filter too, so filtered meetings' Docs are never read;
        # the use case keeps it as a second check.
        return GmailGeminiNotesSource(
            build_gmail_service(creds), GoogleDocsTranscriptReader(build_docs_service(creds)),
            title_predicate=title_filter)

    source = MultiAccountTranscriptSource(
        store, make_source, ledger.has_prefix, date.today, lambda: datetime.now(UTC))
    return IngestTranscripts(
        source,
        ledger,
        ingest_run_factory(meetings_dir, engine_name, model, trace_dir,
                           archive_path=archive_path or paths.archive_path()),
        lambda title: resolve_meeting(title, aliases),
        title_filter,
        lambda: datetime.now(UTC),
    )


# ---------- reminders ----------

def _parse_time(text: str) -> time:
    try:
        return time.fromisoformat(text.strip())
    except ValueError:
        raise ValueError(f"digest time must be HH:MM, not '{text}'") from None


def _flag(name: str) -> bool:
    return (os.getenv(name) or "on").strip() != "off"


def my_names(accounts: list[Account]) -> list[str]:
    """How the owner appears in notes: Settings, else guessed from the addresses."""
    load_dotenv()
    saved = [n.strip() for n in (os.getenv(MY_NAMES_SETTING) or "").split(",") if n.strip()]
    return saved or names_from_emails([a.email for a in accounts])


def reminder_recipient(accounts: list[Account]) -> str:
    """The connected address reminders go to (Settings, else the first account);
    "" when nothing is connected."""
    load_dotenv()
    wanted = (os.getenv(REMINDER_TO) or "").strip().casefold()
    emails = [a.email for a in accounts]
    return next((e for e in emails if e.casefold() == wanted), emails[0] if emails else "")


def reminders_ready(account: Account) -> bool:
    """Whether this account's sign-in allows sending and calendar reading."""
    return token_has_scopes(_account_store(None).token_path(account.key), REMINDER_SCOPES)


def load_all_items(meetings_dir: Path | None = None) -> dict[str, list]:
    """Every meeting's tracker items; an unreadable tracker is skipped."""
    meetings_dir = Path(meetings_dir or paths.meetings_dir())
    items = {}
    for db in sorted(meetings_dir.glob("*.db")):
        if not is_valid_slug(db.stem):
            continue
        try:
            repo = SqliteTrackerRepository(db)
            try:
                items[db.stem] = repo.all()
            finally:
                repo.close()
        except Exception:  # corrupt/locked tracker: leave it out of reminders
            continue
    return items


def meeting_dates() -> dict[str, list[date]]:
    """Dates each meeting was held (processed notes), for stuck detection."""
    ledger = SqliteIngestLedger(paths.ledger_path())
    try:
        dates: dict[str, list[date]] = {}
        for slug, day in ledger.done_meetings():
            dates.setdefault(slug, []).append(day)
        return dates
    finally:
        ledger.close()


def _account_credentials(account: Account):
    return load_google_credentials(
        _credentials_file(None), _account_store(None).token_path(account.key),
        interactive=False, required_scopes=SCOPES)


class _LazyNotifier:
    """Builds the Gmail sender on the first send, so a run with nothing to send
    never touches Google."""

    def __init__(self, account: Account) -> None:
        self._account, self._notifier = account, None

    def send(self, to: str, subject: str, body: str) -> None:
        if self._notifier is None:
            creds = _account_credentials(self._account)
            self._notifier = GmailNotifier(build_gmail_service(creds), self._account.email)
        self._notifier.send(to, subject, body)


@dataclass
class ReminderRun:
    digest: str = "off"  # sent / not_due / already_sent / weekend / off / skipped / error
    briefs: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def run_reminders(now: datetime | None = None, test_digest: bool = False) -> ReminderRun:
    """One reminder pass (the scheduled job runs this every few minutes): the
    digest when due, and briefs for tracked meetings starting soon."""
    load_dotenv()
    now = now or datetime.now().astimezone()
    run = ReminderRun()
    accounts = _account_store(None).list()
    to = reminder_recipient(accounts)
    if not to:
        run.digest = "skipped"
        run.problems.append("No Gmail account connected; connect one in Settings")
        return run
    sender = next(a for a in accounts if a.email == to)
    if not reminders_ready(sender):
        run.digest = "skipped"
        run.problems.append(f"Reconnect {to} in Settings to allow reminders "
                            "(sending email and reading your calendar)")
        return run
    names = my_names(accounts)
    log = SqliteReminderLog(paths.reminder_log_path())
    notifier = _LazyNotifier(sender)
    own = [a.email for a in accounts]
    try:
        if test_digest or _flag(DIGEST_ON):
            digest = SendDigest(load_all_items, meeting_dates, notifier, log, own, PAGE_URL)
            try:
                run.digest = digest.execute(
                    to, names, now, _parse_time(os.getenv(DIGEST_TIME) or DEFAULT_DIGEST_TIME),
                    test=test_digest)
            except Exception as e:  # report; the briefs still run
                run.digest = "error"
                run.problems.append(f"digest: {e}")
        if not test_digest and _flag(BRIEF_ON):
            ready = [a for a in accounts if reminders_ready(a)]
            calendars = MultiCalendarSource({
                a.email: _LazyCalendar(a) for a in ready})
            aliases = load_or_create_aliases(CONFIG_DIR.expanduser() / "meeting_aliases.json")
            meetings_dir = paths.meetings_dir()

            def load_project(slug: str):
                if not is_valid_slug(slug) or not (meetings_dir / f"{slug}.db").is_file():
                    return None
                repo = SqliteTrackerRepository(meetings_dir / f"{slug}.db")
                try:
                    return repo.all()
                finally:
                    repo.close()

            briefs = SendBriefs(calendars, lambda title: resolve_meeting(title, aliases),
                                load_project, notifier, log, own)
            try:
                run.briefs = briefs.execute(to, names, now)
            except Exception as e:
                run.problems.append(f"brief: {e}")
            run.problems += [f"calendar {who}: {err}" for who, err in calendars.errors.items()]
            skipped = [a.email for a in accounts if a not in ready]
            if skipped:
                run.problems.append("no calendar access yet (Reconnect): " + ", ".join(skipped))
    finally:
        log.close()
    return run


class _LazyCalendar:
    def __init__(self, account: Account) -> None:
        self._account = account

    def upcoming(self, start: datetime, end: datetime):
        creds = _account_credentials(self._account)
        return GoogleCalendarSource(build_calendar_service(creds)).upcoming(start, end)
