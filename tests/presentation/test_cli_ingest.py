import sqlite3
from types import SimpleNamespace
from datetime import UTC, date, datetime

import pytest

from standup_copilot.domain.entities.extraction import ExtractedItem, Extraction
from standup_copilot.domain.entities.meeting_transcript import (
    FetchProblem,
    FetchResult,
    MeetingTranscript,
)
from standup_copilot.domain.repositories.agent_engine import AgentEngine, AgentOutcome
from standup_copilot.domain.repositories.transcript_source import TranscriptSource
from standup_copilot.domain.usecases.ingest_transcripts import IngestTranscripts
from standup_copilot.presentation import cli, di

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _ledger_in_tmp(tmp_path, monkeypatch):
    """The run lock lives next to the ledger: keep it out of the repo."""
    monkeypatch.setenv("STANDUP_INGEST_LEDGER", str(tmp_path / "lock-home" / "ingest.db"))
    monkeypatch.setenv("STANDUP_ACCOUNTS_DIR", str(tmp_path / "accounts"))
    monkeypatch.setattr(di, "list_accounts", lambda **k: [])
SECRET_TEXT = "Maya: SECRET-TRANSCRIPT-BODY"


class FakeSource(TranscriptSource):
    def __init__(self, transcripts=(), problems=()):
        self.result = FetchResult(transcripts=list(transcripts), problems=list(problems))

    def fetch_new(self, since, exclude_ids):
        return self.result

    def fetch_ids(self, ids):
        return FetchResult()


class FakeLedger:
    def __init__(self):
        self.recorded = []

    def reset_failed(self): pass
    def retry_candidates(self, max_attempts): return []
    def capped_ids(self, max_attempts): return set()
    def done_ids(self): return set()
    def done_doc_ids(self): return set()
    def done_meetings(self): return {}
    def latest_done_date(self): return None
    def get(self, sid): return None

    def record(self, *args, **kwargs):
        self.recorded.append(args)


class FakeRun:
    def __init__(self, error=None):
        self.error = error

    def execute(self, request):
        class R:
            pass
        r = R()
        r.error = self.error
        r.writes = {"inserted": [1, 2, 3], "updated": [4], "resolved": [5]}
        r.trace_location = "traces/x.jsonl"
        return r


def _transcript(sid="m1", day=1):
    return MeetingTranscript(
        source_id=sid, meeting_title="Larkspur Standup", meeting_date=date(2026, 11, day),
        email_time=NOW, transcript=SECRET_TEXT,
        doc_url="https://docs.google.com/document/d/x",
    )


def _use_case(source, run=None):
    ledger = FakeLedger()
    uc = IngestTranscripts(
        source, ledger, lambda slug: run or FakeRun(), lambda title: "larkspur-standup",
        lambda title: True, lambda: NOW,
    )
    return uc, ledger


def _patch(monkeypatch, uc, seen=None):
    def build(engine, model, **kw):
        if seen is not None:
            seen.update(engine=engine, model=model, **kw)
        return uc
    monkeypatch.setattr(di, "build_ingest", build)


def test_cli_ingest_prints_report_exit_0(monkeypatch, capsys):
    uc, _ = _use_case(FakeSource([_transcript()]))
    _patch(monkeypatch, uc)

    code = cli.main(["ingest"])

    out = capsys.readouterr().out
    assert code == 0
    assert "2026-11-01 | larkspur-standup | processed | +3 ~1 ✓1" in out
    assert "processed 1 · failed 0 · pending 0 · skipped 0 · filtered 0" in out
    assert "SECRET-TRANSCRIPT-BODY" not in out


def test_cli_ingest_exit_1_on_failed(monkeypatch, capsys):
    uc, _ = _use_case(FakeSource([_transcript()]), run=FakeRun(error="x" * 300))
    _patch(monkeypatch, uc)

    code = cli.main(["ingest"])

    out = capsys.readouterr().out
    assert code == 1
    assert "failed 1" in out
    row = next(l for l in out.splitlines() if "| failed |" in l)
    assert row.endswith("x" * 97 + "...") and len(row.split(" | ")[3]) == 100


def test_cli_ingest_auth_error_exit_2_no_traceback(monkeypatch, capsys):
    def boom(engine, model, **kw):
        raise di.GoogleAuthError("token revoked")
    monkeypatch.setattr(di, "build_ingest", boom)

    code = cli.main(["ingest"])

    cap = capsys.readouterr()
    assert code == 2
    assert "token revoked" in cap.err
    assert "Traceback" not in cap.err + cap.out


def test_cli_ingest_dry_run_flag_passed(monkeypatch, capsys):
    uc, ledger = _use_case(FakeSource([_transcript()]))
    seen = {}
    _patch(monkeypatch, uc, seen)

    code = cli.main(["ingest", "--dry-run", "--since", "2026-11-01",
                     "--engine", "raw", "--model", "m1"])

    out = capsys.readouterr().out
    assert code == 0
    assert "would_process" in out
    assert ledger.recorded == []
    assert seen["engine"] == "raw" and seen["model"] == "m1"


def test_cli_ingest_retry_failed_flag_passed(monkeypatch):
    calls = []
    uc, _ = _use_case(FakeSource())
    real = uc.execute
    uc.execute = lambda since, dry_run=False, retry_failed=False: (
        calls.append((since, dry_run, retry_failed)) or real(since, dry_run, retry_failed))
    _patch(monkeypatch, uc)
    cli.main(["ingest", "--retry-failed", "--since", "2026-11-02"])
    assert calls == [(date(2026, 11, 2), False, True)]


def test_cli_ingest_problem_row_shows_error_pending_exit_0(monkeypatch, capsys):
    problem = FetchProblem(source_id="p1", kind="no_transcript", reason="tab empty",
                           meeting_title="Larkspur Standup", meeting_date=date(2026, 11, 3),
                           email_time=NOW)
    uc, _ = _use_case(FakeSource(problems=[problem]))
    _patch(monkeypatch, uc)
    code = cli.main(["ingest"])
    out = capsys.readouterr().out
    assert code == 0
    assert "2026-11-03 | larkspur-standup | pending | tab empty" in out


def _tracker_db(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    sqlite3.connect(path).close()


@pytest.fixture
def meetings(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("STANDUP_MEETINGS_DIR", str(tmp_path / "data_store" / "meetings"))
    return tmp_path / "data_store" / "meetings"


def test_tracker_list_meeting(meetings, capsys):
    from standup_copilot.data.repositories.sqlite_tracker_repository import (
        SqliteTrackerRepository,
    )
    SqliteTrackerRepository(meetings / "alpha-standup.db")  # creates schema
    assert cli.main(["tracker", "list", "--meeting", "alpha-standup"]) == 0
    assert "no items" in capsys.readouterr().out


def test_tracker_list_unknown_meeting_lists_known(meetings, capsys):
    _tracker_db(meetings / "alpha-standup.db")
    _tracker_db(meetings / "beta-sync.db")
    code = cli.main(["tracker", "list", "--meeting", "gamma"])
    err = capsys.readouterr().err
    assert code == 1
    assert "error: no tracker for meeting 'gamma' (known: alpha-standup, beta-sync)" in err


@pytest.mark.parametrize("slug", ["../x", "A", "a/b", "a.b", ""])
def test_tracker_list_rejects_unsafe_slug(meetings, capsys, slug):
    code = cli.main(["tracker", "list", "--meeting", slug])
    err = capsys.readouterr().err
    assert code == 1 and err.startswith("error:")
    assert not (meetings.parent / "x.db").exists()


def _stub_google(monkeypatch):
    monkeypatch.setitem(di.ENGINES, "raw", lambda model: object())
    monkeypatch.setattr(di, "load_google_credentials", lambda c, t, interactive: "c")
    monkeypatch.setattr(di, "build_gmail_service", lambda c: "g")
    monkeypatch.setattr(di, "build_docs_service", lambda c: "d")


def _build(tmp_path, **kw):
    return di.build_ingest(
        "raw", None, accounts_dir=tmp_path / "acc", credentials_file=tmp_path / "c.json",
        aliases_file=tmp_path / "a.json", meetings_dir=tmp_path / "m",
        ledger_path=tmp_path / "l.db", trace_dir=tmp_path / "tr", **kw)


def test_build_ingest_wires_lazily_without_network(tmp_path, monkeypatch):
    _stub_google(monkeypatch)
    monkeypatch.setattr(di, "load_google_credentials",
                        lambda c, t, interactive: pytest.fail("no auth at build time"))
    monkeypatch.setenv("INGEST_TITLE_FILTER", "sync, Retro")

    uc = _build(tmp_path)

    assert isinstance(uc, IngestTranscripts)
    assert (tmp_path / "a.json").exists() and (tmp_path / "l.db").exists()
    assert uc._title_filter("Team RETRO") and not uc._title_filter("Standup")
    assert uc._resolve("Acme Update Standup") == "acme-standup"


def test_build_ingest_no_accounts_is_auth_error_at_fetch(tmp_path, monkeypatch):
    _stub_google(monkeypatch)
    uc = _build(tmp_path)
    with pytest.raises(di.GoogleAuthError, match="No Gmail account connected"):
        uc.execute(None)


def test_tracker_list_meeting_and_db_are_mutually_exclusive(meetings, capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["tracker", "list", "--meeting", "a", "--db", "x.db"])
    assert e.value.code == 2


def test_make_run_rejects_bad_slug(tmp_path, monkeypatch):
    _stub_google(monkeypatch)
    uc = _build(tmp_path)
    for bad in ("../x", "/abs", ""):
        with pytest.raises(ValueError, match="invalid meeting slug"):
            uc._make_run(bad)
    assert not (tmp_path / "x.db").exists()


@pytest.mark.parametrize("raw", [None, "", ",", " , ,", "  "])
def test_title_filter_without_needles_captures_every_notes_email(monkeypatch, raw):
    if raw is None:
        monkeypatch.delenv("INGEST_TITLE_FILTER", raising=False)
    else:
        monkeypatch.setenv("INGEST_TITLE_FILTER", raw)
    f = di._title_filter()
    assert f("Daily Standup") and f("Design review") and f("")


def test_path_defaults_are_absolute_under_project_root(monkeypatch):
    monkeypatch.delenv("STANDUP_MEETINGS_DIR", raising=False)
    monkeypatch.delenv("STANDUP_INGEST_LEDGER", raising=False)
    from standup_copilot.presentation import paths
    for p in (paths.meetings_dir(), paths.ledger_path(), paths.trace_dir()):
        assert p.is_absolute() and paths.PROJECT_ROOT in p.parents


def test_path_env_overrides(monkeypatch, tmp_path):
    from standup_copilot.presentation import paths
    monkeypatch.setenv("STANDUP_MEETINGS_DIR", str(tmp_path / "m"))
    monkeypatch.setenv("STANDUP_INGEST_LEDGER", str(tmp_path / "l.db"))
    assert paths.meetings_dir() == tmp_path / "m"
    assert paths.ledger_path() == tmp_path / "l.db"


def test_cli_ingest_non_interactive_flag_accepted(monkeypatch):
    uc, _ = _use_case(FakeSource())
    seen = {}
    _patch(monkeypatch, uc, seen)
    assert cli.main(["ingest", "--non-interactive"]) == 0
    assert "interactive_auth" not in seen


def test_cli_ingest_prints_needs_sign_in_accounts(monkeypatch, capsys):
    from standup_copilot.domain.entities.account import Account
    uc, _ = _use_case(FakeSource())
    _patch(monkeypatch, uc)
    monkeypatch.setattr(di, "list_accounts", lambda **k: [
        Account(key="k1", email="a@x.test"),
        Account(key="k2", email="b@x.test", status="needs_sign_in")])

    assert cli.main(["ingest"]) == 0

    out = capsys.readouterr().out
    assert "account b@x.test needs sign-in: connect it again in the web page" in out
    assert "a@x.test" not in out


def test_cli_ingest_auth_error_still_prints_needs_sign_in_lines(monkeypatch, capsys):
    from standup_copilot.domain.entities.account import Account

    class AllFail:
        def execute(self, since, dry_run=False, retry_failed=False):
            raise di.GoogleAuthError("sign-in expired")

    monkeypatch.setattr(di, "build_ingest", lambda *a, **k: AllFail())
    monkeypatch.setattr(di, "list_accounts", lambda **k: [
        Account(key="k2", email="b@x.test", status="needs_sign_in")])

    code = cli.main(["ingest"])

    cap = capsys.readouterr()
    assert code == 2
    assert "account b@x.test needs sign-in" in cap.out
    assert "sign-in expired" in cap.err


def test_cli_ingest_auth_error_lists_accounts_without_migrating(monkeypatch, capsys):
    from standup_copilot.domain.entities.account import Account

    class AllFail:
        def execute(self, since, dry_run=False, retry_failed=False):
            raise di.GoogleAuthError("sign-in expired")

    calls = []
    monkeypatch.setattr(di, "build_ingest", lambda *a, **k: AllFail())
    monkeypatch.setattr(di, "list_accounts", lambda **k: calls.append(k) or [
        Account(key="k2", email="b@x.test", status="needs_sign_in")])

    assert cli.main(["ingest"]) == 2
    assert calls == [{"migrate": False}]


def test_cli_ingest_auth_error_survives_list_accounts_failure(monkeypatch, capsys):
    class AllFail:
        def execute(self, since, dry_run=False, retry_failed=False):
            raise di.GoogleAuthError("sign-in expired")

    def broken(**k):
        raise OSError("accounts index unreadable")

    monkeypatch.setattr(di, "build_ingest", lambda *a, **k: AllFail())
    monkeypatch.setattr(di, "list_accounts", broken)

    code = cli.main(["ingest"])

    cap = capsys.readouterr()
    assert code == 2
    assert "sign-in expired" in cap.err
    assert "accounts index unreadable" not in cap.err + cap.out
    assert "Traceback" not in cap.err + cap.out


def test_cli_ingest_lists_accounts_inside_lock(monkeypatch):
    uc, _ = _use_case(FakeSource())
    _patch(monkeypatch, uc)
    seen = []

    def accounts():
        with ingest_lock(paths.ingest_lock_path()) as got:
            seen.append(got)
        return []
    monkeypatch.setattr(di, "list_accounts", accounts)
    cli.main(["ingest"])
    assert seen == [False]


def test_cli_ingest_no_accounts_exits_2_with_connect_message(tmp_path, monkeypatch, capsys):
    _stub_google(monkeypatch)
    monkeypatch.setenv("STANDUP_MEETINGS_DIR", str(tmp_path / "m"))
    monkeypatch.setenv("STANDUP_ACCOUNTS_DIR", str(tmp_path / "acc"))
    monkeypatch.setattr(di, "_migration", lambda *a, **k: type("M", (), {"run": lambda s: None})())
    monkeypatch.setenv("GOOGLE_CREDENTIALS_FILE", str(tmp_path / "c.json"))
    monkeypatch.setattr(di.paths, "meetings_dir", lambda: tmp_path / "m")

    assert cli.main(["ingest", "--engine", "raw"]) == 2

    assert "No Gmail account connected; connect one in the web page" in capsys.readouterr().err


def test_cli_ingest_refresh_error_during_get_exits_2(monkeypatch, capsys):
    """A token revoked mid-run (RefreshError inside messages.get) stops the run."""
    from google.auth.exceptions import RefreshError

    from standup_copilot.data.google.gmail_gemini_source import GmailGeminiNotesSource
    from standup_copilot.data.repositories.in_memory_ingest_ledger import (
        InMemoryIngestLedger,
    )
    from tests.data.fakes_google import FakeGmailService, _Request

    class Revoked(FakeGmailService):
        def get(self, **kw):
            return _Request(error=RefreshError("invalid_grant: Token has been revoked"))

    ledger = InMemoryIngestLedger()
    ledger.record("m1", "larkspur-standup", date(2026, 11, 1), NOW, "pending", "", False)
    source = GmailGeminiNotesSource(Revoked([{"id": "m1"}]), reader=None)
    uc = IngestTranscripts(source, ledger, lambda slug: FakeRun(),
                           lambda title: "larkspur-standup", lambda title: True, lambda: NOW)
    _patch(monkeypatch, uc)

    code = cli.main(["ingest", "--non-interactive"])

    cap = capsys.readouterr()
    assert code == 2
    assert "invalid_grant" in cap.err and "Traceback" not in cap.err + cap.out
    entry = ledger.get("m1")
    assert (entry.status, entry.attempts) == ("pending", 0)


# --- final fix wave: run lock, report rows, tracker close ----------------------

from standup_copilot.presentation import paths  # noqa: E402
from standup_copilot.presentation.ingest_lock import ingest_lock  # noqa: E402


def test_ingest_lock_is_exclusive_and_released(tmp_path):
    lock = tmp_path / "sub" / "ingest.lock"
    with ingest_lock(lock) as first:
        assert first is True
        with ingest_lock(lock) as second:
            assert second is False
    with ingest_lock(lock) as again:  # released on exit
        assert again is True


def test_ingest_lock_released_when_body_raises(tmp_path):
    lock = tmp_path / "ingest.lock"
    with pytest.raises(RuntimeError):
        with ingest_lock(lock) as got:
            assert got
            raise RuntimeError("boom")
    with ingest_lock(lock) as again:
        assert again is True


def test_lock_path_next_to_ledger():
    assert paths.ingest_lock_path() == paths.ledger_path().parent / "ingest.lock"


def test_cli_ingest_exits_0_when_another_ingest_runs(monkeypatch, capsys):
    built = []
    monkeypatch.setattr(di, "build_ingest", lambda *a, **k: built.append(1))
    with ingest_lock(paths.ingest_lock_path()) as held:
        assert held
        code = cli.main(["ingest"])
    assert code == 0 and built == []
    assert "another ingest is running" in capsys.readouterr().out


def test_cli_ingest_holds_lock_during_execute(monkeypatch, capsys):
    seen = []

    class Probe:
        def execute(self, since, dry_run=False, retry_failed=False):
            with ingest_lock(paths.ingest_lock_path()) as second:
                seen.append(second)
            from standup_copilot.domain.entities.ingest_report import IngestReport
            return IngestReport()

    monkeypatch.setattr(di, "build_ingest", lambda *a, **k: Probe())
    assert cli.main(["ingest"]) == 0
    assert seen == [False]


def test_cli_row_without_title_shows_short_id_only(monkeypatch, capsys):
    problem = FetchProblem(source_id="18c2f3a9b7d4e5f6", kind="unavailable",
                           reason="OSError: offline", meeting_title="",
                           meeting_date=None, email_time=None)
    uc, _ = _use_case(FakeSource(problems=[problem]))
    _patch(monkeypatch, uc)
    cli.main(["ingest"])
    out = capsys.readouterr().out
    assert "- | email …b7d4e5f6 | pending | OSError: offline" in out
    assert "mail.google.com" not in out


class _Repo:
    closed = 0

    def close(self):
        _Repo.closed += 1


def test_make_run_closes_tracker_after_each_run(tmp_path, monkeypatch):
    class UC:
        def __init__(self, fail):
            self.fail = fail

        def execute(self, request):
            if self.fail:
                raise RuntimeError("boom")
            return "result"

    outcomes = iter([False, True])
    monkeypatch.setattr(di, "build_process_transcript",
                        lambda db, engine, model, trace_dir, confirm_closes=False: (UC(next(outcomes)), _Repo()))
    _Repo.closed = 0
    make_run = di.ingest_run_factory(tmp_path / "m", "raw", None, tmp_path / "tr")
    assert make_run("larkspur-standup").execute("req") == "result"
    assert _Repo.closed == 1
    with pytest.raises(RuntimeError):
        make_run("larkspur-standup").execute("req")
    assert _Repo.closed == 2
    with pytest.raises(ValueError, match="invalid meeting slug"):
        make_run("../x")


def test_sqlite_tracker_repository_close(tmp_path):
    import sqlite3 as _sqlite3

    from standup_copilot.data.repositories.sqlite_tracker_repository import (
        SqliteTrackerRepository,
    )
    repo = SqliteTrackerRepository(tmp_path / "t.db")
    repo.close()
    with pytest.raises(_sqlite3.ProgrammingError):
        repo.list_open()


def test_config_dir_is_isolated_from_real_home(tmp_path):
    """Guard: di's legacy-token migration must never see the owner's real token."""
    from standup_copilot.data.repositories.in_memory_ingest_ledger import InMemoryIngestLedger
    from standup_copilot.data.google.file_account_store import FileAccountStore
    assert di.CONFIG_DIR.is_relative_to(tmp_path)
    m = di._migration(FileAccountStore(tmp_path / "acc"), InMemoryIngestLedger(),
                      tmp_path / "c.json")
    assert m._legacy == di.CONFIG_DIR / "google_token.json"  # resolved at call time


def test_real_ingests_require_the_owners_ok_to_close(tmp_path, monkeypatch):
    seen = {}

    class _Repo:
        def close(self):
            pass

    def build(db, engine, model, trace_dir, confirm_closes=False):
        seen["confirm_closes"] = confirm_closes
        return SimpleNamespace(execute=lambda req: "r"), _Repo()

    monkeypatch.setattr(di, "build_process_transcript", build)
    di.ingest_run_factory(tmp_path / "m", "raw", None, tmp_path / "tr")("acme-standup").execute("q")
    assert seen == {"confirm_closes": True}
