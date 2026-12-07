"""The standups page: AppTest with fake di account functions, tmp dirs, no network."""
import json
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from standup_copilot.domain.entities.account import Account
from standup_copilot.domain.entities.ingest_report import IngestLine, IngestReport
from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.presentation import di, paths
from standup_copilot.presentation import web_helpers as wh

APP = str(Path(__file__).resolve().parents[2] / "standup_copilot/presentation/web.py")
TIMEOUT = 30


def _line(outcome="processed", writes=None, error=None, slug="acme-standup"):
    return IngestLine("id1", slug, "Acme Standup", date(2026, 12, 1), outcome,
                      writes if writes is not None else {}, error, None)


class FakeIngest:
    def __init__(self, report):
        self.report, self.calls = report, []

    def execute(self, since, **kwargs):
        self.calls.append((since, kwargs))
        return self.report


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("STANDUP_MEETINGS_DIR", str(tmp_path / "meetings"))
    monkeypatch.setenv("STANDUP_INGEST_LEDGER", str(tmp_path / "ledger.db"))
    monkeypatch.setenv("STANDUP_ACCOUNTS_DIR", str(tmp_path / "accounts"))
    monkeypatch.setenv("STANDUP_ENV_FILE", str(tmp_path / ".env"))
    monkeypatch.setenv("STANDUP_EVAL_RESULTS", str(tmp_path / "results"))
    monkeypatch.setenv("STANDUP_PROJECTS", str(tmp_path / "projects.json"))
    monkeypatch.setenv("STANDUP_FEEDBACK_LOG", str(tmp_path / "feedback.jsonl"))
    monkeypatch.setattr(di.paths, "trace_dir", lambda: tmp_path / "traces")
    for name in di.SETTING_NAMES:  # registered so monkeypatch restores what Save sets
        monkeypatch.setenv(name, "x")
        monkeypatch.delenv(name)
    monkeypatch.setenv("OPENAI_MODEL", "fake-model")
    monkeypatch.setattr(di, "load_dotenv", lambda *a, **k: None)  # never the real .env
    return tmp_path


class FakeAccounts:
    """Stands in for di's account functions; records calls."""

    def __init__(self, accounts=()):
        self.accounts = list(accounts)
        self.list_calls, self.connected, self.disconnected = [], [], []
        self.connect_error = None

    def install(self, monkeypatch):
        monkeypatch.setattr(di, "list_accounts", self.list)
        monkeypatch.setattr(di, "connect_account", self.connect)
        monkeypatch.setattr(di, "disconnect_account", self.disconnect)
        return self

    def list(self, migrate=True):
        self.list_calls.append(migrate)
        return list(self.accounts)

    def connect(self, email):
        self.connected.append(email)
        if self.connect_error:
            raise self.connect_error
        self.accounts = [a for a in self.accounts if a.email != email] + [
            Account(key="n" + str(len(self.accounts)), email=email)]
        return self.accounts[-1]

    def disconnect(self, key):
        self.disconnected.append(key)
        self.accounts = [a for a in self.accounts if a.key != key]
        return 0


@pytest.fixture(autouse=True)
def fake_accounts(env, monkeypatch):
    return FakeAccounts().install(monkeypatch)


A = Account(key="k1", email="a@x.com", last_fetched=datetime(2026, 12, 1, 9, 30, tzinfo=UTC))
B = Account(key="k2", email="b@x.com")
STALE = Account(key="k3", email="c@x.com", status="needs_sign_in", last_error="token expired")


def _app() -> AppTest:
    return AppTest.from_file(APP, default_timeout=TIMEOUT).run()


def _texts(at: AppTest) -> str:
    parts = [e.value for kind in ("markdown", "caption", "info", "success", "warning", "error")
             for e in getattr(at, kind)]
    return "\n".join(str(p) for p in parts)


def _tracker(db: Path, summary: str, owner="Maya", seen=None, state="open",
             due="2026-12-04") -> None:
    from standup_copilot.data.repositories.sqlite_tracker_repository import (
        SqliteTrackerRepository)
    seen = seen or date.today()
    db.parent.mkdir(parents=True, exist_ok=True)
    SqliteTrackerRepository(db).add(TrackerItem(
        type="action", summary=summary, owner=owner, due_date=due,
        state=state, first_seen=seen, last_seen=seen,
        source_quote="q", meeting_date=seen))


def _items(at: AppTest):
    """The action-items table: the last dataframe on the page."""
    return at.tabs[1].dataframe[-1].value


def test_tabs_items_and_ask_together_then_settings(env):
    at = _app()
    assert not at.exception
    assert [t.label for t in at.tabs] == ["Today", "Action items & Ask", "Trust", "Settings"]
    assert at.title[0].value == "Standup Copilot"
    assert at.button(key="fetch").label == "Fetch latest notes"
    _today, items, _trust, settings = at.tabs
    assert any(h.value == "Ask your meetings" for h in items.subheader)
    assert not [b for b in items.button if b.key and b.key.startswith(("signin", "s_"))]
    assert at.sidebar.selectbox.len == 0


def _add(db: Path, summary: str, owner: str, kind="action", due=None) -> None:
    from standup_copilot.data.repositories.sqlite_tracker_repository import (
        SqliteTrackerRepository)
    db.parent.mkdir(parents=True, exist_ok=True)
    repo = SqliteTrackerRepository(db)
    today = date.today()
    repo.add(TrackerItem(type=kind, summary=summary, owner=owner, due_date=due, state="open",
                         first_seen=today, last_seen=today, source_quote="q",
                         meeting_date=today))
    repo.close()


def test_today_groups_meetings_into_projects_and_scores_my_work(env):
    from standup_copilot.domain.entities.project import ProjectAssignment
    meetings, today = env / "meetings", date.today()
    late = str(today - timedelta(days=2))
    _add(meetings / "calm-standup.db", "Fine", "Maya", due=str(today + timedelta(days=30)))
    _add(meetings / "busy-standup.db", "busy blocker", "none", kind="blocker")
    _add(meetings / "busy-standup.db", "busy late", "Maya", due=late)
    _add(meetings / "busy-standup.db", "theirs late", "Omar", due=late)
    _add(meetings / "busy-client-review.db", "client ask", "Maya", kind="blocker")
    _add(meetings / "maya-omar-1on1.db", "career chat", "Maya")
    di.save_settings({"STANDUP_MY_NAMES": "Maya"})
    di.save_projects({
        "busy-standup": ProjectAssignment(series="busy-standup", project="Busy", confirmed=True),
        "busy-client-review": ProjectAssignment(series="busy-client-review", project="Busy"),
        "maya-omar-1on1": ProjectAssignment(series="maya-omar-1on1", project=None,
                                            confirmed=True)})
    at = _app()

    assert not at.exception
    tab = at.tabs[0]
    metrics = {m.label: m.value for m in tab.metric if m.label != "Your health"}
    assert metrics == {"Projects": "2", "Need attention": "0", "Your overdue": "1",
                       "Due today": "0", "Your open blockers": "1"}
    assert [m.value for m in tab.metric if m.label == "Your health"] == ["86/100", "100/100"]
    text = " ".join(m.value for m in tab.markdown)
    assert text.index("**Busy**") < text.index("Calm Standup")
    assert "1 open blocker" in text and "1 overdue" in text
    assert any("2 yours open · 2 others' open · 2 meeting series" in c.value
               for c in tab.caption)
    assert any("Settings › Projects" in i.value for i in tab.info)
    mine, other, unowned = tab.dataframe
    assert list(mine.value["item"]) == ["busy late"]
    assert list(mine.value["project"]) == ["Busy"]
    assert list(other.value["item"]) == ["career chat"]
    assert list(unowned.value["blocker"]) == ["busy blocker"]

    picker = at.selectbox(key="f_project")
    assert "project:Busy" in picker.options or "Busy" in picker.options
    at.selectbox(key="f_project").select("project:Busy").run()
    table = _items(at)
    assert list(table["yours"])[:2] == [True, True] and not list(table["yours"])[-1]
    assert "meeting" in list(at.tabs[1].dataframe[-1].proto.column_order)


def test_today_asks_before_closing_what_the_agent_says_is_done(env):
    import json
    from standup_copilot.data.repositories.sqlite_tracker_repository import (
        SqliteTrackerRepository)
    db = env / "meetings" / "acme-standup.db"
    _add(db, "Ship invoices", "Maya")
    _add(db, "Fix login", "Maya")
    repo = SqliteTrackerRepository(db)
    for item_id, quote in ((1, "invoices went out"), (2, "login looks fixed")):
        repo.save(repo.get(item_id).model_copy(update={
            "proposed_close": quote, "proposed_on": date.today()}))
    repo.close()
    di.save_settings({"STANDUP_MY_NAMES": "Maya"})
    at = _app()
    tab = at.tabs[0]
    assert any(h.value == "Done? Waiting for your OK (2)" for h in tab.subheader)
    assert any("invoices went out" in c.value for c in tab.caption)

    at.button(key="ok-acme-standup-1").click().run()
    at.button(key="no-acme-standup-2").click().run()
    assert not at.exception
    repo = SqliteTrackerRepository(db)
    assert (repo.get(1).state, repo.get(1).closed_quote) == ("resolved", "invoices went out")
    assert repo.get(2).state == "open" and not repo.get(2).awaiting_ok
    repo.close()
    log = [json.loads(line) for line in (env / "feedback.jsonl").read_text().splitlines()]
    assert [(e["action"], e["item_id"]) for e in log] == [("accept_close", 1),
                                                          ("reject_close", 2)]
    assert not any("Waiting for your OK" in h.value for h in at.tabs[0].subheader)


def test_today_without_projects_or_name(env):
    at = _app()
    assert any("Set your name" in i.value for i in at.tabs[0].info)
    di.save_settings({"STANDUP_MY_NAMES": "Maya"})
    at = _app()
    assert any("No projects yet" in i.value for i in at.tabs[0].info)


def test_settings_projects_table_saves_and_confirms(env, monkeypatch):
    from standup_copilot.domain.entities.project import ProjectAssignment
    from standup_copilot.domain.usecases.suggest_projects import SuggestReport
    _tracker(env / "meetings" / "acme-standup.db", "x")
    _tracker(env / "meetings" / "acme-review.db", "y")

    def suggest(only_new=True, **kw):
        di.save_projects({s: ProjectAssignment(series=s, project="Acme", reason="client work")
                          for s in ("acme-standup", "acme-review")})
        return SuggestReport(suggested=[], skipped=[])

    monkeypatch.setattr(di, "suggest_projects", suggest)
    at = _app()
    assert at.button(key="p_suggest").label == "Suggest projects for 2 new meeting(s)"
    at.button(key="p_suggest").click().run()
    assert not at.exception
    table = at.tabs[3].dataframe[0].value
    assert list(table["project"]) == ["Acme", "Acme"]
    assert list(table["status"]) == ["suggested", "suggested"]
    at.button(key="p_save").click().run()
    assert all(a.confirmed for a in di.load_projects().values())
    assert any("Projects saved" in s.value for s in at.success)


def test_no_accounts_shows_connect_prompt(env):
    at = _app()
    assert "No Gmail account connected" in _texts(at)
    assert at.button(key="signin").label == "Sign in with Google"


def test_page_lists_accounts_with_status(env, fake_accounts):
    fake_accounts.accounts = [A, B, STALE]
    at = _app()

    text = _texts(at)
    for email in ("a@x.com", "b@x.com", "c@x.com"):
        assert email in text
    assert "2026-12-01 09:30 UTC" in text and "never" in text
    assert "token expired" in text
    assert "needs sign-in" in text
    assert at.button(key="reconnect-k3").label == "Reconnect"
    assert [b.key for b in at.button if b.key and b.key.startswith("reconnect-")] == ["reconnect-k3"]
    assert at.button(key="disconnect-k1").label == "Disconnect"


def test_migrates_only_on_first_render(env, fake_accounts):
    fake_accounts.accounts = [A]
    at = _app()
    at.button(key="fetch").click().run()
    at.run()
    assert fake_accounts.list_calls[0] is True
    assert all(c is False for c in fake_accounts.list_calls[1:])
    assert len(fake_accounts.list_calls) >= 3


def test_sign_in_button_calls_connect_with_typed_email(env, fake_accounts):
    at = _app()
    at.text_input(key="connect_email").input("new@x.com")
    at.button(key="signin").click().run()

    assert not at.exception
    assert fake_accounts.connected == ["new@x.com"]
    assert "new@x.com" in _texts(at)


def test_sign_in_without_email_does_not_call_connect(env, fake_accounts):
    at = _app()
    at.button(key="signin").click().run()
    assert fake_accounts.connected == [] and not at.exception


def test_connect_error_shows_error_not_exception(env, fake_accounts):
    fake_accounts.accounts = [A]
    fake_accounts.connect_error = di.ConnectError("sign-in timed out")
    at = _app()
    at.text_input(key="connect_email").input("new@x.com")
    at.button(key="signin").click().run()

    assert not at.exception
    assert any("sign-in timed out" in str(e.value) for e in at.error)
    assert [a.email for a in fake_accounts.accounts] == ["a@x.com"]


def test_reconnect_calls_connect_with_account_email(env, fake_accounts):
    fake_accounts.accounts = [STALE]
    at = _app()
    at.button(key="reconnect-k3").click().run()
    assert not at.exception and fake_accounts.connected == ["c@x.com"]


def test_disconnect_calls_di_and_refreshes(env, fake_accounts):
    fake_accounts.accounts = [A, B]
    at = _app()
    at.button(key="disconnect-k1").click().run()

    assert not at.exception and fake_accounts.disconnected == ["k1"]
    assert "**a@x.com**" not in _texts(at) and "**b@x.com**" in _texts(at)
    assert "Disconnected a@x.com." in _texts(at)


def test_disconnect_while_ingest_running_shows_busy(env, fake_accounts):
    from standup_copilot.presentation.ingest_lock import ingest_lock

    fake_accounts.accounts = [A]
    at = _app()
    with ingest_lock(paths.ingest_lock_path()) as held:
        assert held
        at.button(key="disconnect-k1").click().run()

    assert not at.exception and fake_accounts.disconnected == []
    assert "Another ingest is running" in "\n".join(str(i.value) for i in at.info)


def test_fetch_shows_summary_and_problem_emails_with_links(env, fake_accounts, monkeypatch):
    fake_accounts.accounts = [A, B]
    report = IngestReport([
        IngestLine("k1:g1", "s-standup", "Standup", date(2026, 12, 1), "processed", {}, None, None),
        IngestLine("k2:g2", "s-standup", "Standup", date(2026, 12, 1), "failed", {}, "boom", None)],
        filtered=2)
    seen = {}

    def build(engine, model, **kw):
        seen.update(engine=engine, model=model, **kw)
        return FakeIngest(report)

    monkeypatch.setattr(di, "build_ingest", build)
    at = _app()
    at.button(key="fetch").click().run()

    assert not at.exception
    assert seen["engine"] == "langgraph" and "interactive_auth" not in seen
    assert "processed 1 · failed 1" in _texts(at) and "filtered 2" in _texts(at)
    table = at.dataframe[0].value
    assert list(table["outcome"]) == ["failed"] and list(table["error"]) == ["boom"]
    assert "authuser=b%40x.com#all/g2" in table["email"][0]


def test_fetch_uses_engine_saved_in_settings(env, monkeypatch):
    monkeypatch.setenv("STANDUP_ENGINE", "raw")
    seen = []
    monkeypatch.setattr(di, "build_ingest",
                        lambda engine, model, **kw: seen.append(engine) or FakeIngest(IngestReport()))
    at = _app()
    at.button(key="fetch").click().run()
    assert seen == ["raw"]


def test_auth_error_shows_setup_warning(env, monkeypatch):
    def build(engine, model, **kw):
        raise di.GoogleAuthError("No valid Google token and interactive login is disabled")

    monkeypatch.setattr(di, "build_ingest", build)
    at = _app()

    at.button(key="fetch").click().run()

    assert not at.exception
    text = "\n".join(str(w.value) for w in at.warning)
    assert "No valid Google token" in text
    assert "Reconnect the account in Settings" in text


def test_unexpected_error_never_raises(env, monkeypatch):
    def build(engine, model, **kw):
        raise RuntimeError("kaput")

    monkeypatch.setattr(di, "build_ingest", build)
    at = _app()
    at.button(key="fetch").click().run()
    assert not at.exception
    assert "kaput" in _texts(at)


def _all_projects(at: AppTest) -> AppTest:
    return at.selectbox(key="f_project").select("All projects").run()


def test_defaults_to_latest_project_without_meeting_column(env):
    meetings = env / "meetings"
    today = date.today()
    _tracker(meetings / "team-standup.db", "Old thing", seen=today - timedelta(days=3))
    _tracker(meetings / "design-notes.db", "New thing", owner="Arun", seen=today)
    _tracker(meetings / "Bad Name.db", "hidden")
    at = _app()

    assert not at.exception
    picker = at.selectbox(key="f_project")
    assert list(picker.options) == ["Design Notes", "Team Standup", "All projects"]
    assert picker.value == "design-notes"
    assert "Design Notes" in [h.value for h in at.subheader]
    table = _items(at)
    assert list(table["item"]) == ["New thing"]
    assert "meeting" not in list(at.tabs[1].dataframe[-1].proto.column_order)


def test_switch_project_and_all_projects(env):
    meetings = env / "meetings"
    today = date.today()
    _tracker(meetings / "team-standup.db", "Old thing", seen=today - timedelta(days=3))
    _tracker(meetings / "design-notes.db", "New thing", seen=today)
    at = _app()
    at.selectbox(key="f_project").select("team-standup").run()
    assert list(_items(at)["item"]) == ["Old thing"]
    _all_projects(at)
    table = _items(at)
    assert list(table["item"]) == ["New thing", "Old thing"]
    assert list(table["meeting"]) == ["design-notes", "team-standup"]
    assert "meeting" in list(at.tabs[1].dataframe[-1].proto.column_order)
    assert "2 of 2 items" in _texts(at)


def test_sort_oldest_first(env):
    meetings = env / "meetings"
    today = date.today()
    _tracker(meetings / "a-standup.db", "Old", seen=today - timedelta(days=3))
    _tracker(meetings / "b-notes.db", "New", seen=today)
    at = _all_projects(_app())
    at.segmented_control(key="f_sort").set_value("Oldest first").run()
    assert list(_items(at)["item"]) == ["Old", "New"]


def test_filter_by_owner(env):
    meetings = env / "meetings"
    _tracker(meetings / "a-standup.db", "Maya's", owner="Maya")
    _tracker(meetings / "a-standup.db", "Arun's", owner="Arun")
    at = _app()
    assert list(at.multiselect(key="f_owner").options) == ["Arun", "Maya"]
    at.multiselect(key="f_owner").select("Arun").run()
    assert list(_items(at)["item"]) == ["Arun's"]
    assert "1 of 2 items" in _texts(at)


def test_my_tasks_uses_name_guessed_from_account(env, fake_accounts):
    fake_accounts.accounts = [Account(key="k9", email="maya.lee@x.com")]
    db = env / "meetings" / "a-standup.db"
    _tracker(db, "Mine", owner="Maya Lee")
    _tracker(db, "Shared", owner="Arun, maya lee")
    _tracker(db, "Theirs", owner="Arun")
    at = _app()
    assert not at.toggle(key="f_mine").value  # everyone's items, mine first
    table = _items(at)
    assert list(table["item"])[2] == "Theirs" and list(table["yours"]) == [True, True, False]
    at.toggle(key="f_mine").set_value(True).run()
    assert sorted(_items(at)["item"]) == ["Mine", "Shared"]


def test_my_tasks_uses_saved_names(env, fake_accounts):
    fake_accounts.accounts = [Account(key="k9", email="maya.lee@x.com")]
    di.save_settings({"STANDUP_MY_NAMES": "Arun"})
    db = env / "meetings" / "a-standup.db"
    _tracker(db, "Mine", owner="Maya Lee")
    _tracker(db, "Theirs", owner="Arun")
    at = _app()
    at.toggle(key="f_mine").set_value(True).run()
    assert list(_items(at)["item"]) == ["Theirs"]


def test_my_tasks_disabled_without_any_name(env):
    _tracker(env / "meetings" / "a-standup.db", "x")
    at = _app()
    assert at.toggle(key="f_mine").disabled and not at.toggle(key="f_mine").value


def test_date_range_defaults_to_last_two_weeks_and_can_widen(env):
    meetings = env / "meetings"
    today = date.today()
    _tracker(meetings / "a-standup.db", "Recent", seen=today - timedelta(days=2))
    _tracker(meetings / "b-notes.db", "Ancient", seen=today - timedelta(days=40))
    at = _all_projects(_app())
    assert list(_items(at)["item"]) == ["Recent"]
    at.date_input(key="f_dates").set_value((today - timedelta(days=60), today)).run()
    assert list(_items(at)["item"]) == ["Recent", "Ancient"]


def test_today_only(env):
    db = env / "meetings" / "a-standup.db"
    today = date.today()
    _tracker(db, "Today's", seen=today)
    _tracker(db, "Yesterday's", seen=today - timedelta(days=1))
    at = _app()
    assert len(_items(at)) == 2
    at.toggle(key="f_today").set_value(True).run()
    assert list(_items(at)["item"]) == ["Today's"]
    assert at.date_input(key="f_dates").disabled


def test_filters_matching_nothing_show_info(env):
    _tracker(env / "meetings" / "a-standup.db", "Done", state="resolved")
    at = _app()
    at.toggle(key="f_open").set_value(True).run()
    assert "No items match these filters" in _texts(at)


def test_no_items_shows_info(env):
    at = _app()
    assert not at.exception
    assert "No action items yet" in _texts(at)


def test_fetch_while_another_ingest_runs_shows_info(env, monkeypatch):
    from standup_copilot.presentation.ingest_lock import ingest_lock

    built = []
    monkeypatch.setattr(di, "build_ingest", lambda *a, **k: built.append(1))
    at = _app()
    with ingest_lock(paths.ingest_lock_path()) as held:
        assert held
        at.button(key="fetch").click().run()

    assert not at.exception and built == []
    assert "Another ingest is running" in "\n".join(str(i.value) for i in at.info)


def test_list_meetings_sorted_and_valid_only(tmp_path):
    for name in ("b-meet.db", "a-meet.db", "Bad.db", "notes.txt"):
        (tmp_path / name).write_text("")
    assert wh.list_meetings(tmp_path) == ["a-meet", "b-meet"]
    assert wh.list_meetings(tmp_path / "missing") == []


def test_paths_honour_dotenv(tmp_path, monkeypatch):
    import dotenv
    envfile = tmp_path / ".env"
    envfile.write_text(f"STANDUP_MEETINGS_DIR={tmp_path / 'm'}\n"
                       f"STANDUP_INGEST_LEDGER={tmp_path / 'l.db'}\n")
    monkeypatch.delenv("STANDUP_MEETINGS_DIR", raising=False)
    monkeypatch.delenv("STANDUP_INGEST_LEDGER", raising=False)
    monkeypatch.setattr(paths, "load_dotenv", lambda: dotenv.load_dotenv(envfile))

    assert paths.meetings_dir() == tmp_path / "m"
    assert paths.ledger_path() == tmp_path / "l.db"
    monkeypatch.delenv("STANDUP_MEETINGS_DIR")  # undo what load_dotenv set
    monkeypatch.delenv("STANDUP_INGEST_LEDGER")


def test_corrupt_tracker_db_shows_error_not_exception(env):
    meetings = env / "meetings"
    meetings.mkdir()
    (meetings / "broken-standup.db").write_text("this is not a sqlite database")
    at = _app()
    assert not at.exception
    assert any("broken-standup" in str(e.value) for e in at.error)


def test_config_dir_is_isolated_from_real_home(tmp_path):
    """Guard: di's legacy-token migration must never see the owner's real token."""
    from standup_copilot.data.repositories.in_memory_ingest_ledger import InMemoryIngestLedger
    from standup_copilot.data.google.file_account_store import FileAccountStore
    assert di.CONFIG_DIR.is_relative_to(tmp_path)
    m = di._migration(FileAccountStore(tmp_path / "acc"), InMemoryIngestLedger(),
                      tmp_path / "c.json")
    assert m._legacy == di.CONFIG_DIR / "google_token.json"  # resolved at call time


def test_account_load_failure_shows_error_and_page_still_renders(env, fake_accounts,
                                                                 monkeypatch):
    def broken(migrate=True):
        raise OSError("accounts index unreadable")
    monkeypatch.setattr(di, "list_accounts", broken)
    at = _app()
    assert not at.exception
    assert "Could not read connected accounts: accounts index unreadable" in [
        e.value for e in at.error]
    assert at.button(key="fetch").label == "Fetch latest notes"
    assert at.button(key="signin").label == "Sign in with Google"


def test_settings_save_writes_env_and_applies(env):
    at = _app()
    at.text_input(key="s_url").input("http://gw:9/v1")
    at.text_input(key="s_key").input("sk-test")
    at.text_input(key="s_model").input("m1")
    at.text_input(key="s_title").input("standup, sync")
    at.text_input(key="s_names").input("Maya Lee, Maya L")
    at.button(key="s_save").click().run()

    assert not at.exception
    assert "Settings saved." in _texts(at)
    text = (env / ".env").read_text()
    assert 'OPENAI_BASE_URL="http://gw:9/v1"' in text and 'OPENAI_API_KEY="sk-test"' in text
    assert 'INGEST_TITLE_FILTER="standup, sync"' in text
    assert 'STANDUP_MY_NAMES="Maya Lee, Maya L"' in text
    assert "sk-test" not in str(at.text_input(key="s_key").value)


def test_settings_blank_key_keeps_saved_key(env):
    di.save_settings({"OPENAI_API_KEY": "sk-keep"})
    at = _app()
    assert "saved" in at.text_input(key="s_key").placeholder
    at.text_input(key="s_model").input("m2")
    at.button(key="s_save").click().run()
    assert 'OPENAI_API_KEY="sk-keep"' in (env / ".env").read_text()


def test_settings_save_engine(env):
    at = _app()
    at.segmented_control(key="s_engine").set_value("raw")
    at.button(key="s_save").click().run()
    assert 'STANDUP_ENGINE="raw"' in (env / ".env").read_text()
    assert di.default_engine() == "raw"


def test_test_connection_ok_and_error(env, monkeypatch):
    monkeypatch.setattr(di, "check_gateway", lambda: "claude-x")
    at = _app()
    at.button(key="s_test").click().run()
    assert "Gateway OK" in _texts(at) and "claude-x" in _texts(at)

    def down():
        raise ConnectionError("connection refused")
    monkeypatch.setattr(di, "check_gateway", down)
    at.button(key="s_test").click().run()
    assert not at.exception
    assert "Gateway did not answer: connection refused" in _texts(at)


def test_table_is_editable_only_for_owners_due_state(env):
    _tracker(env / "meetings" / "a-standup.db", "Ship")
    at = _app()
    proto = at.tabs[1].dataframe[-1].proto
    assert proto.editing_mode != 0  # a data editor, not a read-only table
    assert list(proto.column_order) == ["date", "yours", "type", "owners", "item", "due", "state", "agent says done",
                                        "closed", "closed by", "said", "stuck", "first seen"]
    save = at.button(key="save_items")
    assert save.disabled and save.label == "No changes to save"


def test_owner_choices_come_from_the_selected_project_only(env):
    meetings = env / "meetings"
    today = date.today()
    _tracker(meetings / "a-standup.db", "A1", owner="Hari, Sam", seen=today)
    _tracker(meetings / "b-notes.db", "B1", owner="Leo", seen=today - timedelta(days=1))
    at = _app()
    assert at.selectbox(key="f_project").value == "a-standup"
    assert list(at.multiselect(key="f_owner").options) == ["Hari", "Sam"]
    owners_col = at.tabs[1].dataframe[-1].proto.columns
    assert "Leo" not in owners_col and "Hari" in owners_col
    at.selectbox(key="f_project").select("b-notes").run()
    assert list(at.multiselect(key="f_owner").options) == ["Leo"]
    assert "Hari" not in at.tabs[1].dataframe[-1].proto.columns


def test_reminders_need_reconnect_for_old_sign_ins(env, fake_accounts):
    fake_accounts.accounts = [A]
    at = _app()
    assert "a@x.com: Reconnect to allow sending email" in _texts(at)
    at.button(key="remind-reconnect-k1").click().run()
    assert fake_accounts.connected == ["a@x.com"]


def test_reminders_save(env, fake_accounts, monkeypatch):
    fake_accounts.accounts = [A, B]
    monkeypatch.setattr(di, "reminders_ready", lambda account: True)
    at = _app()
    assert at.selectbox(key="r_to").value == "a@x.com"
    at.selectbox(key="r_to").select("b@x.com")
    at.time_input(key="r_time").set_value(time(8, 45))
    at.toggle(key="r_brief").set_value(False)
    at.button(key="r_save").click().run()
    assert not at.exception and "Reminders saved." in _texts(at)
    text = (env / ".env").read_text()
    assert 'STANDUP_REMINDER_TO="b@x.com"' in text and 'STANDUP_DIGEST_TIME="08:45"' in text
    assert 'STANDUP_BRIEF="off"' in text and 'STANDUP_DIGEST="on"' in text


def test_send_test_digest(env, fake_accounts, monkeypatch):
    fake_accounts.accounts = [A]
    monkeypatch.setattr(di, "reminders_ready", lambda account: True)
    calls = []
    monkeypatch.setattr(di, "run_reminders", lambda test_digest=False: calls.append(
        test_digest) or di.ReminderRun(digest="sent"))
    at = _app()
    at.button(key="r_test").click().run()
    assert calls == [True] and "Test digest sent to a@x.com." in _texts(at)


def test_stuck_toggle(env):
    _tracker(env / "meetings" / "a-standup.db", "Old", seen=date.today() - timedelta(days=1))
    at = _app()
    at.toggle(key="f_stuck").set_value(True).run()
    assert "No items match these filters" in _texts(at)


# ---------- ask tab ----------

def _archive_corpus(env_path):
    corpus = Path(__file__).resolve().parents[2] / "examples/meetings/acme-standup"
    di.import_meetings(corpus, "acme-standup", "Acme Standup",
                       archive_path=env_path / "archive.db")


def test_ask_tab_empty_archive_explains_import(env, monkeypatch, tmp_path):
    monkeypatch.setenv("STANDUP_ARCHIVE", str(tmp_path / "archive.db"))
    at = _app()
    assert not at.exception
    assert any("No meetings archived yet" in i.value for i in at.tabs[1].info)


def test_ask_tab_runs_research_and_shows_cited_report(env, monkeypatch, tmp_path):
    from standup_copilot.domain.entities.research import ResearchReport
    from standup_copilot.domain.usecases.research_question import ResearchResult

    monkeypatch.setenv("STANDUP_ARCHIVE", str(tmp_path / "archive.db"))
    _archive_corpus(tmp_path)
    asked = []

    class FakeResearch:
        def execute(self, request):
            asked.append(request.question)
            report = ResearchReport(
                question=request.question, answer="It slipped twice.",
                findings=[{"claim": "Planned for Nov 27", "citations": [{
                    "meeting_id": "acme-standup/2026-11-02", "line": 1,
                    "quote": "The payments launch is planned for November 27."}]}],
                open_questions=["Who owns load testing?"])
            return ResearchResult(report, steps=3, trace_location="t.jsonl",
                                  trace_summary={"tool_calls": 4, "tokens_in": 100,
                                                 "latency_ms": 2500})

    monkeypatch.setattr(di, "build_research", lambda **kw: FakeResearch())
    at = _app()
    assert any("7 archived meetings" in c.value for c in at.tabs[1].caption)
    at.text_input(key="ask_question").input("Why is payments late?")
    at.button(key="ask_submit").click().run(timeout=TIMEOUT)
    assert not at.exception
    assert asked == ["Why is payments late?"]
    text = " ".join(m.value for m in at.tabs[1].markdown)
    assert "It slipped twice." in text and "planned for November 27" in text
    assert any("Who owns load testing?" in w.value for w in at.tabs[1].warning)
    assert [m.value for m in at.tabs[1].metric][-4:-2] == ["3", "4"]


def test_ask_tab_failure_never_raises(env, monkeypatch, tmp_path):
    monkeypatch.setenv("STANDUP_ARCHIVE", str(tmp_path / "archive.db"))
    _archive_corpus(tmp_path)

    def boom(**kw):
        raise RuntimeError("gateway down")

    monkeypatch.setattr(di, "build_research", boom)
    at = _app()
    at.text_input(key="ask_question").input("anything")
    at.button(key="ask_submit").click().run(timeout=TIMEOUT)
    assert not at.exception
    assert any("gateway down" in e.value for e in at.tabs[1].error)


# ---------- pre-standup brief ----------

def test_brief_section_shows_flags(env, monkeypatch, tmp_path):
    from standup_copilot.domain.entities.brief import StandupBrief
    from standup_copilot.domain.usecases.research_question import ResearchResult

    monkeypatch.setenv("STANDUP_ARCHIVE", str(tmp_path / "archive.db"))
    _archive_corpus(tmp_path)
    calls = []

    class FakeBrief:
        def execute(self, slug, day):
            calls.append((slug, day))
            brief = StandupBrief(
                question="brief", answer="The launch slipped.",
                findings=[{"kind": "slipped_date", "claim": "Launch moved to Dec 4",
                           "citations": [
                               {"meeting_id": "acme-standup/2026-11-02", "line": 1,
                                "quote": "planned for November 27"},
                               {"meeting_id": "acme-standup/2026-11-10", "line": 3,
                                "quote": "December 4"}]}],
                open_questions=["Who owns load testing?"])
            return ResearchResult(brief, steps=3, trace_location="t.jsonl",
                                  trace_summary={"model_calls": 3, "tool_calls": 8})

    monkeypatch.setattr(di, "build_brief", lambda **kw: FakeBrief())
    at = _app()
    assert at.selectbox(key="brief_series").value == "acme-standup"
    at.button(key="brief_go").click().run(timeout=TIMEOUT)
    assert not at.exception
    assert calls and calls[0][0] == "acme-standup"
    text = " ".join(m.value for m in at.tabs[1].markdown)
    assert "The launch slipped." in text and "Launch moved to Dec 4" in text
    assert any("Who owns load testing?" in i.value for i in at.tabs[1].info)


def test_brief_failure_never_raises(env, monkeypatch, tmp_path):
    monkeypatch.setenv("STANDUP_ARCHIVE", str(tmp_path / "archive.db"))
    _archive_corpus(tmp_path)

    def boom(**kw):
        raise RuntimeError("gateway down")

    monkeypatch.setattr(di, "build_brief", boom)
    at = _app()
    at.button(key="brief_go").click().run(timeout=TIMEOUT)
    assert not at.exception
    assert any("gateway down" in e.value for e in at.tabs[1].error)


# ---------- trust tab ----------

def test_trust_tab_shows_scores_and_what_the_guard_caught(env):
    results = env / "results"
    (results / "research").mkdir(parents=True)
    (results / "20261201-184104-raw.json").write_text(json.dumps({
        "engine": "raw", "model": "m", "started_at": "2026-12-01T18:41:04",
        "passed": 12, "failed": 1, "errored": 0}))
    (results / "research" / "r.json").write_text(json.dumps({
        "engine": "research", "model": "m", "started_at": "2026-12-05T12:05:17",
        "passed": 8, "failed": 0, "errored": 0}))
    traces = env / "traces"
    traces.mkdir()
    (traces / "20261205-120000-research.jsonl").write_text("\n".join(json.dumps(e) for e in [
        {"kind": "model", "tokens_in": 100, "latency_ms": 1000},
        {"kind": "submit", "output": ["x"], "error": "quote not found on line 3"},
        {"kind": "submit", "output": "ok", "error": None}]))
    at = _app()
    assert not at.exception
    trust = at.tabs[2]
    metrics = {m.label: m.value for m in trust.metric}
    assert metrics["Extraction evals"] == "12/13"
    assert metrics["Ask (research) evals"] == "8/8"
    assert metrics["Bad outputs caught"] == "1"
    text = " ".join(m.value for m in trust.markdown)
    assert "Quotes are checked" in text and "**1** invented quotes" in text
    assert len(trust.dataframe) == 2


def test_trust_tab_with_no_history(env):
    at = _app()
    assert not at.exception
    assert {m.label: m.value for m in at.tabs[2].metric}["Bad outputs caught"] == "0"
