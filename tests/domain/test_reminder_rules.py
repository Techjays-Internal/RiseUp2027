from datetime import date, datetime

from standup_copilot.domain.entities.reminder import Digest, DigestEntry
from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.domain.rules import reminders as r

MON, TUE, WED, THU, FRI = (date(2026, 11, 30), date(2026, 12, 1), date(2026, 12, 2),
                           date(2026, 12, 3), date(2026, 12, 4))
SAT, NEXT_MON = date(2026, 12, 5), date(2026, 12, 7)


def _item(id=1, owner="Sharon Joseph", due=None, state="open", first=MON, last=MON,
          summary=None):
    return TrackerItem(id=id, type="action", summary=summary or f"item {id}", owner=owner,
                       due_date=due, state=state, first_seen=first, last_seen=last,
                       source_quote="q", meeting_date=last)


def _ids(section):
    return [e.item.id for e in section]


def test_is_mine():
    assert r.is_mine("Hari, sharon joseph", ["Sharon Joseph"])
    assert not r.is_mine("Hari", ["Sharon Joseph"])
    assert not r.is_mine("Sharon Joseph", [])
    assert not r.is_mine("Sharon Joseph", ["  "])


def test_parse_due():
    assert r.parse_due("2026-12-03") == THU
    assert r.parse_due("unknown") is None and r.parse_due(None) is None
    assert r.parse_due("by Friday") is None


def test_next_workday():
    assert r.next_workday(MON) == TUE
    assert r.next_workday(FRI) == NEXT_MON
    assert r.next_workday(SAT) == NEXT_MON


def test_stuck_counts_meetings_after_last_seen():
    dates = [MON, TUE, WED, THU, FRI, NEXT_MON]
    assert r.is_stuck(_item(last=MON), dates, threshold=5)
    assert not r.is_stuck(_item(last=TUE), dates, threshold=5)  # only 4 since
    assert not r.is_stuck(_item(last=MON, state="resolved"), dates, threshold=5)
    assert not r.is_stuck(_item(last=MON), [], threshold=5)


def test_build_digest_sections_mine_and_open_only():
    items = {"team-standup": [
        _item(1, due="2026-12-01"),                     # overdue (today = WED)
        _item(2, due="2026-12-02"),                     # due today
        _item(3, due="2026-12-03"),                     # due next workday
        _item(4, due="2026-12-09"),                     # later: no due section
        _item(5, owner="Hari", due="2026-12-01"),       # not mine
        _item(6, due="2026-12-01", state="resolved"),   # done
        _item(7, due="2026-12-01", state="ignored"),    # ignored
        _item(8, first=WED, last=WED),                  # new today
    ]}
    d = r.build_digest(items, ["Sharon Joseph"], today=WED, since=TUE,
                       meeting_dates={"team-standup": [MON, TUE, WED]})
    assert _ids(d.overdue) == [1] and _ids(d.due_today) == [2] and _ids(d.due_soon) == [3]
    assert _ids(d.new) == [8] and _ids(d.stuck) == []
    assert all(e.project == "team-standup" for e in d.overdue)
    assert not d.is_empty


def test_friday_nudge_covers_monday():
    items = {"m": [_item(1, due="2026-12-07"), _item(2, due="2026-12-08")]}
    d = r.build_digest(items, ["Sharon Joseph"], today=FRI, since=THU, meeting_dates={})
    assert _ids(d.due_soon) == [1]


def test_new_since_is_exclusive_of_the_last_digest_day():
    items = {"m": [_item(1, first=TUE, last=TUE), _item(2, first=WED, last=WED)]}
    d = r.build_digest(items, ["Sharon Joseph"], today=WED, since=TUE, meeting_dates={})
    assert _ids(d.new) == [2]


def test_stuck_in_digest():
    items = {"m": [_item(1, last=MON)]}
    dates = {"m": [MON, TUE, WED, THU, FRI, NEXT_MON]}
    d = r.build_digest(items, ["Sharon Joseph"], today=NEXT_MON, since=FRI, meeting_dates=dates)
    assert _ids(d.stuck) == [1]


def test_empty_digest():
    assert r.build_digest({}, ["Sharon Joseph"], today=WED, since=TUE,
                          meeting_dates={}).is_empty


def test_render_digest_groups_and_counts():
    d = Digest(overdue=[DigestEntry("team-standup", _item(1, due="2026-12-01", summary="Ship it"))],
               due_today=[], due_soon=[], stuck=[],
               new=[DigestEntry("design-notes", _item(2, summary="Review", owner="Sharon, Hari"))])
    subject, body = r.render_digest(d, WED, "http://localhost:8501")
    assert subject == "Standup Copilot — 1 overdue · 0 due today · 1 new (Wed 2 Dec)"
    assert "Overdue (1)" in body and "Team Standup" in body
    assert "Ship it — Sharon Joseph (due 2026-12-01)" in body
    assert "New since last digest (1)" in body and "Review — Sharon, Hari" in body
    assert "Due today" not in body  # empty sections are left out
    assert "http://localhost:8501" in body


def test_render_empty_digest_is_all_clear():
    subject, body = r.render_digest(Digest([], [], [], [], []), WED, "http://x")
    assert "all clear" in subject and "Nothing" in body


def test_render_brief_mine_first_grouped_by_owner():
    items = [_item(1, owner="Hari", summary="A"), _item(2, owner="Sharon Joseph", summary="B"),
             _item(3, owner="unknown", summary="C"), _item(4, owner="Hari", summary="D"),
             _item(5, owner="Hari", summary="E", state="resolved")]
    subject, body = r.render_brief("team-standup", items, ["Sharon Joseph"],
                                   datetime(2026, 12, 2, 10, 0))
    assert subject == "Before Team Standup at 10:00 — 4 open items"
    assert body.index("Sharon Joseph (you)") < body.index("Hari") < body.index("No owner")
    assert "- D" in body and "- E" not in body


def test_render_brief_without_open_items():
    _, body = r.render_brief("m", [], [], datetime(2026, 12, 2, 10, 0))
    assert body.startswith("No open items.")
