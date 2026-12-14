from datetime import date

import pandas as pd
import pytest

from standup_copilot.domain.entities.project import ProjectAssignment
from standup_copilot.presentation import web_helpers as wh


def a(series, project, confirmed=True, reason=""):
    return ProjectAssignment(series=series, project=project, confirmed=confirmed, reason=reason)


def row(meeting, day, owner="Omar"):
    return {"meeting": meeting, "date": date(2026, 12, day), "owner": owner}


def test_project_choices_group_series_and_order_by_latest_activity():
    rows = [row("acme-standup", 1), row("acme-review", 4), row("new-one", 3),
            row("maya-1on1", 5), row("old", 2)]
    choices = wh.project_choices(rows, {"acme-standup": a("acme-standup", "Acme"),
                                        "acme-review": a("acme-review", "Acme"),
                                        "maya-1on1": a("maya-1on1", None),
                                        "old": a("old", "Old")})
    assert [(k, label, series) for k, label, series in choices] == [
        ("other", "Other meetings (1:1s, general)", ("maya-1on1",)),
        ("project:Acme", "Acme", ("acme-review", "acme-standup")),
        ("new-one", "New One", ("new-one",)),
        ("project:Old", "Old", ("old",))]


def test_mine_first_keeps_order_within_groups():
    rows = wh.mark_mine([row("a", 1, "Omar"), row("a", 2, "Maya Lee"), row("a", 3, "Ana"),
                         row("a", 4, "maya")], ["Maya"])
    assert [r["date"].day for r in wh.mine_first_rows(rows)] == [2, 4, 1, 3]
    assert not any(r["yours"] for r in wh.mark_mine([row("a", 1, "Maya")], []))


def test_project_table_round_trip_confirms_and_unsorts():
    saved = {"acme-standup": a("acme-standup", "Acme", False, "client standup"),
             "maya-1on1": a("maya-1on1", None, False)}
    rows = wh.project_rows(["acme-standup", "maya-1on1", "new-one"], saved)
    assert rows[0] == {"meeting": "acme-standup", "title": "Acme Standup", "project": "Acme",
                       "not a project": False, "status": "suggested", "why": "client standup"}
    assert rows[1]["not a project"] and rows[2]["status"] == "not sorted"

    rows[0]["project"] = " Acme Corp "
    rows[2]["project"] = ""
    result = wh.assignments_from_rows(pd.DataFrame(rows), saved)
    assert result["acme-standup"] == a("acme-standup", "Acme Corp", True, "client standup")
    assert result["maya-1on1"].project is None and result["maya-1on1"].confirmed
    assert "new-one" not in result


def test_bad_project_name_raises():
    with pytest.raises(ValueError):
        wh.assignments_from_rows([{"meeting": "x", "project": "y" * 80}], {})
