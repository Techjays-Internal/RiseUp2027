"""di reminder pass: tmp dirs, fake Google services, no network."""
import base64
import json
from datetime import date, datetime, timedelta
from email import message_from_bytes, policy

import pytest
from types import SimpleNamespace

from standup_copilot.data.google.credentials import READ_SCOPES, SCOPES
from standup_copilot.data.google.file_account_store import FileAccountStore
from standup_copilot.data.repositories.sqlite_ingest_ledger import SqliteIngestLedger
from standup_copilot.data.repositories.sqlite_tracker_repository import SqliteTrackerRepository
from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.presentation import di

TZ = datetime(2026, 12, 2).astimezone().tzinfo
WED_0931 = datetime(2026, 12, 2, 9, 31, tzinfo=TZ)


class FakeGmail:
    def __init__(self):
        self.sent = []

    def users(self):
        return self

    def messages(self):
        return self

    def send(self, userId, body):
        msg = message_from_bytes(base64.urlsafe_b64decode(body["raw"]), policy=policy.default)
        self.sent.append(msg)
        return self

    def execute(self):
        return {}


class FakeCalendar:
    def __init__(self, items):
        self.items = items

    def events(self):
        return self

    def list(self, **kw):
        return self

    def execute(self, num_retries=0):
        return {"items": self.items}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("STANDUP_ACCOUNTS_DIR", str(tmp_path / "acc"))
    monkeypatch.setenv("STANDUP_INGEST_LEDGER", str(tmp_path / "l.db"))
    monkeypatch.setenv("STANDUP_MEETINGS_DIR", str(tmp_path / "m"))
    monkeypatch.setenv("STANDUP_REMINDER_LOG", str(tmp_path / "r.db"))
    for name in di.SETTING_NAMES:
        monkeypatch.setenv(name, "x")
        monkeypatch.delenv(name)
    monkeypatch.setattr(di, "load_dotenv", lambda *a, **k: None)
    monkeypatch.setattr(di, "CONFIG_DIR", tmp_path / "cfg")
    gmail, events = FakeGmail(), []
    monkeypatch.setattr(di, "_account_credentials", lambda account: account.email)
    monkeypatch.setattr(di, "build_gmail_service", lambda creds: gmail)
    monkeypatch.setattr(di, "build_calendar_service", lambda creds: FakeCalendar(events))
    return SimpleNamespace(dir=tmp_path, gmail=gmail, events=events)


def _account(env, email="sharon.joseph@x.com", scopes=SCOPES):
    return FileAccountStore(env.dir / "acc").put(
        email, json.dumps({"token": "t", "scopes": scopes}))


def _tracker(env, slug="team-standup", owner="Sharon Joseph", due="2026-12-01"):
    (env.dir / "m").mkdir(exist_ok=True)
    repo = SqliteTrackerRepository(env.dir / "m" / f"{slug}.db")
    d = date(2026, 11, 30)
    repo.add(TrackerItem(type="action", summary="Ship it", owner=owner, due_date=due,
                         state="open", first_seen=d, last_seen=d, source_quote="q",
                         meeting_date=d))
    repo.close()


def test_no_account(env):
    run = di.run_reminders(WED_0931)
    assert run.digest == "skipped"
    assert run.problems == ["No Gmail account connected; connect one in Settings"]


def test_old_sign_in_asks_to_reconnect_and_sends_nothing(env):
    _account(env, scopes=READ_SCOPES)
    _tracker(env)
    run = di.run_reminders(WED_0931)
    assert "Reconnect sharon.joseph@x.com" in run.problems[0] and env.gmail.sent == []


def test_digest_sent_once_to_own_address_with_my_items(env):
    _account(env)
    _tracker(env)
    _tracker(env, owner="Hari")
    run = di.run_reminders(WED_0931)
    assert run.digest == "sent" and run.problems == []
    msg = env.gmail.sent[0]
    assert msg["To"] == msg["From"] == "sharon.joseph@x.com"
    assert "1 overdue" in msg["Subject"] and "Ship it — Sharon Joseph" in msg.get_content()
    assert "Hari" not in msg.get_content()
    assert di.run_reminders(WED_0931 + timedelta(minutes=5)).digest == "already_sent"
    assert len(env.gmail.sent) == 1


def test_digest_time_and_off_switch(env, monkeypatch):
    _account(env)
    monkeypatch.setenv("STANDUP_DIGEST_TIME", "10:00")
    assert di.run_reminders(WED_0931).digest == "not_due"
    monkeypatch.setenv("STANDUP_DIGEST", "off")
    assert di.run_reminders(WED_0931.replace(hour=11)).digest == "off"
    assert env.gmail.sent == []


def test_test_digest_ignores_time_and_log(env):
    _account(env)
    run = di.run_reminders(WED_0931.replace(hour=7), test_digest=True)
    assert run.digest == "sent" and env.gmail.sent[0]["Subject"].startswith("[test] ")
    assert di.run_reminders(WED_0931).digest == "sent"  # the real one still goes out


def test_recipient_setting_must_be_connected(env, monkeypatch):
    _account(env)
    _account(env, "me@gmail.com")
    monkeypatch.setenv("STANDUP_REMINDER_TO", "ME@gmail.com")
    di.run_reminders(WED_0931)
    assert env.gmail.sent[0]["To"] == "me@gmail.com"
    monkeypatch.setenv("STANDUP_REMINDER_TO", "boss@corp.com")  # not connected: first account
    accounts = FileAccountStore(env.dir / "acc").list()
    assert di.reminder_recipient(accounts) == accounts[0].email


def test_brief_for_tracked_meeting(env, monkeypatch):
    _account(env)
    _tracker(env)
    monkeypatch.setenv("STANDUP_DIGEST", "off")
    start = (WED_0931 + timedelta(minutes=10)).isoformat()
    env.events += [{"id": "e1", "summary": "Team Standup", "start": {"dateTime": start}},
                   {"id": "e2", "summary": "Lunch", "start": {"dateTime": start}}]
    run = di.run_reminders(WED_0931)
    assert run.briefs == ["Before Team Standup at 09:41 — 1 open items"]
    assert len(env.gmail.sent) == 1
    assert di.run_reminders(WED_0931 + timedelta(minutes=5)).briefs == []


def test_meeting_dates_from_ledger(env):
    ledger = SqliteIngestLedger(env.dir / "l.db")
    ledger.record("k:1", "team-standup", date(2026, 12, 1), None, "done", "", True)
    ledger.record("k:2", "team-standup", date(2026, 12, 2), None, "done", "", True)
    ledger.record("k:3", "team-standup", date(2026, 12, 3), None, "failed", "x", True)
    ledger.close()
    assert sorted(di.meeting_dates()["team-standup"]) == [date(2026, 12, 1), date(2026, 12, 2)]


def test_save_settings_validates_reminder_values(env):
    with pytest.raises(ValueError, match="HH:MM"):
        di.save_settings({"STANDUP_DIGEST_TIME": "9.30am"})
    with pytest.raises(ValueError, match="on or off"):
        di.save_settings({"STANDUP_BRIEF": "maybe"})


def test_cli_remind_prints_outcome(env, monkeypatch, capsys):
    from standup_copilot.presentation import cli
    monkeypatch.setattr(di, "run_reminders", lambda test_digest=False: di.ReminderRun(
        digest="sent" if test_digest else "not_due", briefs=["Before X at 10:00 — 1 open items"]))
    assert cli.main(["remind", "--test-digest"]) == 0
    out = capsys.readouterr().out
    assert "digest: sent" in out and "brief: Before X" in out


def test_cli_remind_fails_when_reconnect_needed(env, monkeypatch, capsys):
    from standup_copilot.presentation import cli
    monkeypatch.setattr(di, "run_reminders", lambda test_digest=False: di.ReminderRun(
        problems=["Reconnect a@x.com in Settings to allow reminders"]))
    assert cli.main(["remind"]) == 1
    assert "warning: Reconnect" in capsys.readouterr().err
