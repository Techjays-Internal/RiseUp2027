from datetime import date, timedelta

from standup_copilot.domain.entities.project import ProjectAssignment
from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.domain.rules.health import explain, project_health, status_for
from standup_copilot.domain.usecases.build_today import BuildToday

TODAY = date(2026, 12, 4)
D0 = date(2026, 11, 2)


def item(n, type="action", owner="Maya", due=None, state="open", seen=TODAY):
    return TrackerItem(id=n, type=type, summary=f"thing {n}", owner=owner, due_date=due,
                       state=state, first_seen=D0, last_seen=seen, source_quote="q",
                       meeting_date=D0)


def a(series, project, confirmed=True):
    return ProjectAssignment(series=series, project=project, confirmed=confirmed)


def test_clean_project_scores_100_and_says_why():
    h = project_health("Acme", {"acme": [item(1, due="2026-12-10"), item(2, type="decision")]},
                       {"acme": [TODAY]}, TODAY)
    assert (h.score, h.status, h.open_work, h.signals) == (100, "on_track", 1, ())
    assert explain(h) == "Nothing of yours overdue, blocked or stuck."
    assert h.early and h.series == ("acme",)


def test_each_signal_costs_points_and_is_capped():
    items = ([item(i, due="2026-12-01") for i in range(1, 7)]  # 6 overdue: 36 -> cap 30
             + [item(10, type="blocker")] + [item(11, type="risk")])
    h = project_health("Acme", {"acme": items}, {"acme": [TODAY]}, TODAY)
    assert [(s.label, s.count, s.penalty) for s in h.signals] == [
        ("overdue", 6, 30), ("open blocker", 1, 8), ("open risk", 1, 3)]
    assert h.score == 59 and h.status == "at_risk"
    assert explain(h) == "6 overdue (−30) · 1 open blocker (−8) · 1 open risk (−3)"


def test_stuck_is_judged_per_series_and_closed_items_dont_count():
    busy = [D0 + timedelta(days=d) for d in range(10)]
    items = {"standup": [item(1, seen=D0), item(2, seen=busy[-1]),
                         item(5, state="resolved", due="2026-11-01"), item(6, state="ignored")],
             "client-review": [item(3, seen=D0), item(4, seen=D0)]}  # met once: not stuck
    h = project_health("Acme", items, {"standup": busy, "client-review": [D0]}, TODAY)
    assert [(s.label, s.count, s.penalty) for s in h.signals] == [("stuck", 1, 6)]
    assert h.score == 94 and h.resolved == 1 and h.meetings == 10 and not h.early
    assert h.last_meeting == busy[-1] and h.series == ("client-review", "standup")


def test_score_never_below_zero_and_bands():
    items = ([item(i, due="2026-11-01") for i in range(10)]
             + [item(20 + i, type="blocker") for i in range(5)]
             + [item(30 + i, type="risk") for i in range(5)])
    assert project_health("x", {"x": items}, {}, TODAY).score >= 0
    assert [status_for(s) for s in (75, 74, 50, 49)] == [
        "on_track", "at_risk", "at_risk", "off_track"]


def test_today_groups_series_into_projects_and_scores_only_my_work():
    items = {
        "acme-standup": [item(1, due="2026-12-01"), item(2, owner="Omar", due="2026-11-01"),
                         item(3, type="blocker", owner="")],
        "acme-client-review": [item(4, type="blocker")],
        "maya-omar-1on1": [item(5), item(6, owner="Omar")],
        "new-series": [item(7, due="2026-12-04")],
    }
    assignments = {"acme-standup": a("acme-standup", "Acme"),
                   "acme-client-review": a("acme-client-review", "acme", confirmed=False),
                   "maya-omar-1on1": a("maya-omar-1on1", None)}
    view = BuildToday().execute(items, {"acme-standup": [TODAY]}, ["Maya"], TODAY, assignments)

    acme, new = view.projects  # worst first; the 1:1 isn't scored
    assert (acme.project, acme.series) == ("Acme", ("acme-client-review", "acme-standup"))
    assert [(s.label, s.count) for s in acme.signals] == [("open blocker", 1), ("overdue", 1)]
    assert (acme.open_work, acme.others_open, acme.suggested, acme.unsorted) == (2, 2, True, False)
    assert (new.project, new.unsorted, new.score) == ("new-series", True, 100)
    assert [e.item.id for e in view.mine.overdue] == [1]  # Omar's overdue item isn't mine
    assert [e.item.id for e in view.mine.due_today] == [7]
    assert [e.item.id for e in view.unowned_blockers] == [3]
    assert [e.item.id for e in view.other_meetings] == [5]
    assert (view.overdue, view.open_blockers, view.needs_attention) == (1, 1, 0)
    assert view.project_of["acme-client-review"] == "Acme"


def test_today_without_assignments_treats_each_series_as_unsorted():
    view = BuildToday().execute({"a": [item(1)], "b": [item(2)]}, {}, ["Maya"], TODAY)
    assert [p.project for p in view.projects] == ["a", "b"]
    assert all(p.unsorted for p in view.projects)
