from datetime import date

from standup_copilot.domain.entities.project import ProjectAssignment
from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.domain.usecases.build_today import BuildToday
from standup_copilot.presentation import cli, di

TODAY = date(2026, 12, 4)


def item(n, type="action", owner="Maya", due=None):
    return TrackerItem(id=n, type=type, summary=f"thing {n}", owner=owner, due_date=due,
                       state="open", first_seen=TODAY, last_seen=TODAY, source_quote="q",
                       meeting_date=TODAY)


def test_format_today_groups_by_project_and_lists_only_my_items():
    view = BuildToday().execute(
        {"calm-standup": [item(1, owner="Arun")],
         "busy-standup": [item(2, due="2026-12-01"), item(3, type="blocker", owner="")],
         "busy-review": [item(4, type="blocker")],
         "maya-1on1": [item(5)]},
        {"busy-standup": [TODAY]}, ["Maya"], TODAY,
        {"busy-standup": ProjectAssignment(series="busy-standup", project="Busy",
                                           confirmed=True),
         "busy-review": ProjectAssignment(series="busy-review", project="Busy"),
         "maya-1on1": ProjectAssignment(series="maya-1on1", project=None, confirmed=True)})
    text = cli.format_today(view)
    assert "2 projects, 0 need attention · yours: 1 overdue, 1 open blockers" in text
    assert text.index("Busy  (") < text.index("Calm Standup  (")
    assert "Busy  (2 yours open, 1 others', last met 04 Dec, early: few meetings, " \
           "grouping suggested, not confirmed)" in text
    assert "Calm Standup  (0 yours open, 1 others'" in text and "not sorted into" in text
    assert "1 open blocker (−8) · 1 overdue (−6)" in text
    assert "Your overdue (1)\n  - [Busy] thing 2 (due 2026-12-01)" in text
    assert "Yours from 1:1s and other meetings (1)\n  - [Maya 1On1] thing 5" in text
    assert "Blockers nobody owns (1)\n  - [Busy] thing 3" in text


def _env(tmp_path, monkeypatch, names=""):
    monkeypatch.setenv("STANDUP_MEETINGS_DIR", str(tmp_path / "meetings"))
    monkeypatch.setenv("STANDUP_INGEST_LEDGER", str(tmp_path / "ledger.db"))
    monkeypatch.setenv("STANDUP_PROJECTS", str(tmp_path / "projects.json"))
    monkeypatch.setattr(di, "list_accounts", lambda migrate=True: [])
    monkeypatch.setattr(di, "load_dotenv", lambda *a, **k: None)
    monkeypatch.setenv("STANDUP_MY_NAMES", names)


def test_today_needs_a_name_then_reports_no_projects(tmp_path, monkeypatch, capsys):
    _env(tmp_path, monkeypatch)
    assert cli.main(["today"]) == 1
    assert "set your name first" in capsys.readouterr().err
    monkeypatch.setenv("STANDUP_MY_NAMES", "Maya")
    assert cli.main(["today"]) == 0
    assert "no projects yet" in capsys.readouterr().out


def test_projects_set_confirms_and_list_shows_state(tmp_path, monkeypatch, capsys):
    _env(tmp_path, monkeypatch)
    from standup_copilot.data.repositories.sqlite_tracker_repository import (
        SqliteTrackerRepository)
    (tmp_path / "meetings").mkdir()
    for slug in ("acme-standup", "maya-1on1", "new-one"):
        SqliteTrackerRepository(tmp_path / "meetings" / f"{slug}.db").close()
    assert cli.main(["projects", "set", "acme-standup", "--project", "Acme"]) == 0
    assert cli.main(["projects", "set", "maya-1on1", "--none"]) == 0
    assert cli.main(["projects", "set", "Bad Slug", "--none"]) == 1
    capsys.readouterr()
    assert cli.main(["projects", "list"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "acme-standup -> Acme [confirmed]", "maya-1on1 -> not a project [confirmed]",
        "new-one -> (not sorted)"]


def test_new_meetings_are_sorted_after_ingest_and_failures_only_warn(monkeypatch, capsys):
    from standup_copilot.domain.usecases.suggest_projects import SuggestReport
    calls = []
    monkeypatch.setattr(di, "unsorted_series", lambda: ["acme-review"])
    monkeypatch.setattr(di, "suggest_projects", lambda only_new=True: calls.append(only_new)
                        or SuggestReport([ProjectAssignment(series="acme-review",
                                                            project="Acme")]))
    cli._sort_new_meetings()
    assert calls == [True]
    assert "project suggestion: acme-review -> Acme" in capsys.readouterr().out

    def down(only_new=True):
        raise ConnectionError("gateway down")
    monkeypatch.setattr(di, "suggest_projects", down)
    cli._sort_new_meetings()
    assert "could not sort new meetings" in capsys.readouterr().err

    monkeypatch.setattr(di, "unsorted_series", lambda: [])
    monkeypatch.setattr(di, "suggest_projects", lambda **k: calls.append("no!"))
    cli._sort_new_meetings()
    assert calls == [True]


def test_review_command_closes_or_keeps_and_today_lists_waiting(tmp_path, monkeypatch, capsys):
    import json
    from standup_copilot.data.repositories.sqlite_tracker_repository import (
        SqliteTrackerRepository)
    _env(tmp_path, monkeypatch, names="Maya")
    monkeypatch.setenv("STANDUP_FEEDBACK_LOG", str(tmp_path / "fb.jsonl"))
    repo = SqliteTrackerRepository(tmp_path / "meetings" / "acme-standup.db")
    for n in (1, 2):
        repo.add(item(n).model_copy(update={"id": None, "proposed_close": f"done {n}",
                                            "proposed_on": TODAY}))
    repo.close()
    assert cli.main(["today"]) == 0
    out = capsys.readouterr().out
    assert "Done? Waiting for your OK (2)" in out
    assert '[acme-standup #1] thing 1: "done 1"' in out
    assert cli.main(["review", "acme-standup", "1", "--yes"]) == 0
    assert cli.main(["review", "acme-standup", "2", "--no"]) == 0
    assert capsys.readouterr().out.splitlines() == ["acme-standup #1: closed",
                                                    "acme-standup #2: kept open"]
    assert cli.main(["review", "acme-standup", "2", "--yes"]) == 1  # nothing waits any more
    assert "no close waiting" in capsys.readouterr().err
    actions = [json.loads(line)["action"] for line in open(tmp_path / "fb.jsonl")]
    assert actions == ["accept_close", "reject_close"]


def test_harness_report_prints_markdown_tables(monkeypatch, capsys):
    from standup_copilot.domain.usecases.build_harness_report import (
        CostSplit, HarnessReport, PeriodStats)
    period = PeriodStats("before 10 Dec", 10, 2, 0, 0, 0, 0, 3, 1, 1, 8, 2)
    report = HarnessReport((period,), (CostSplit("brief", 2, 0.37, 0.64, 0.87, 0.06, 0.75),))
    monkeypatch.setattr(di, "harness_report", lambda: report)
    assert cli.main(["harness-report"]) == 0
    out = capsys.readouterr().out
    assert "| lost to a gateway outage | 2 |" in out
    assert "| accepted on the first try | 75% |" in out
    assert "| brief | 2 | $0.370 | $0.640 | $0.75 | 87% | 6% |" in out
