"""Composition root: the only module that builds data-layer classes."""
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from pathlib import Path

from dotenv import load_dotenv

from standup_copilot.data.agents.langgraph_engine import LangGraphEngine
from standup_copilot.data.agents.raw_loop_engine import RawLoopEngine, ToolMode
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
from standup_copilot.data.repositories.dotenv_settings_store import DotenvSettingsStore
from standup_copilot.data.repositories.jsonl_tracer import JsonlTracer
from standup_copilot.data.repositories.sqlite_ingest_ledger import SqliteIngestLedger
from standup_copilot.data.repositories.sqlite_reminder_log import SqliteReminderLog
from standup_copilot.data.repositories.sqlite_tracker_repository import (
    SqliteTrackerRepository,
)
from standup_copilot.domain.entities.account import Account
from standup_copilot.domain.repositories.agent_engine import AgentEngine
from standup_copilot.domain.repositories.tracker_repository import (
    TrackerReader,
    TrackerRepository,
)
from standup_copilot.domain.entities.eval_case import EvalCase
from standup_copilot.domain.usecases.disconnect_account import DisconnectAccount
from standup_copilot.domain.usecases.edit_item import EditItem, ItemState
from standup_copilot.domain.usecases.grade_extraction import GradeExtraction
from standup_copilot.domain.rules.meetings import is_valid_slug, resolve_meeting
from standup_copilot.domain.usecases.ingest_transcripts import IngestTranscripts
from standup_copilot.domain.usecases.list_items import ListItems
from standup_copilot.domain.usecases.process_transcript import ProcessTranscript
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


def _tool_mode() -> ToolMode:
    mode = os.getenv("TOOL_MODE", "native")
    if mode == "native" or mode == "text":
        return mode
    raise ValueError(f"unknown TOOL_MODE '{mode}' (valid: native, text)")


def _raw_engine(model: str | None) -> AgentEngine:
    mode = _tool_mode()  # validate before building a client
    return RawLoopEngine(make_openai_client(), model or model_name(), mode)


def _langgraph_engine(model: str | None) -> AgentEngine:
    """Native tool calls only: TOOL_MODE does not apply to this engine."""
    return LangGraphEngine(make_chat_model(model), model or model_name())


# Engine registry: adding an engine means adding one entry here.
ENGINES: dict[str, EngineFactory] = {"raw": _raw_engine, "langgraph": _langgraph_engine}


def _engine(engine_name: str, model: str | None) -> AgentEngine:
    factory = ENGINES.get(engine_name)
    if factory is None:
        valid = ", ".join(sorted(ENGINES))
        raise ValueError(f"unknown engine '{engine_name}' (valid: {valid})")
    return factory(model)


def _wire(
    engine: AgentEngine, repo: TrackerRepository, engine_name: str, trace_dir: Path
) -> ProcessTranscript:
    toolbox = Toolbox([SearchTrackerTool(repo), ListOpenItemsTool(repo), ResolveDateTool()])
    validator = SubmissionValidator(repo)
    tracer = JsonlTracer(engine_name, directory=trace_dir)
    return ProcessTranscript(engine, toolbox, validator, repo, repo, tracer)


def build_process_transcript(
    db_path: Path,
    engine_name: str,
    model: str | None,
    trace_dir: Path = Path("traces"),
) -> tuple[ProcessTranscript, TrackerRepository]:
    load_dotenv()  # override=False: an already-set environment variable wins
    engine = _engine(engine_name, model)
    repo = SqliteTrackerRepository(db_path)
    return _wire(engine, repo, engine_name, trace_dir), repo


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
) -> RunEvalSuite:
    load_dotenv()
    engine = _engine(engine_name, model)  # built once: engines are stateless per run
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    def make_run(case: EvalCase) -> tuple[ProcessTranscript, TrackerReader]:
        db_path = work_dir / f"{engine_name}-{case.id}.db"
        db_path.unlink(missing_ok=True)  # every case starts from a brand-new tracker
        repo = SqliteTrackerRepository(db_path)
        repo.seed(case.seed)
        return _wire(engine, repo, engine_name, trace_dir), repo

    return RunEvalSuite(FileEvalCaseSource(cases_root), make_run, GradeExtraction())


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
        return EditItem(repo, repo).execute(item_id, owners, due_date, state)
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
    """Revoke and remove an account, settling its open ledger rows; returns rows settled."""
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
    meetings_dir: Path, engine_name: str, model: str | None, trace_dir: Path
) -> Callable[[str], ProcessTranscript]:
    def make_run(slug: str) -> ProcessTranscript:
        if not is_valid_slug(slug):  # the slug becomes a file name: never trust it
            raise ValueError(f"invalid meeting slug '{slug}'")
        use_case, repo = build_process_transcript(
            meetings_dir / f"{slug}.db", engine_name, model, trace_dir)
        return _ClosingRun(use_case, repo)  # type: ignore[return-value]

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
        ingest_run_factory(meetings_dir, engine_name, model, trace_dir),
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
