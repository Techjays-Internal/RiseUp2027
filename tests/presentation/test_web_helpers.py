from datetime import date, datetime, timezone
from urllib.parse import quote

from standup_copilot.domain.entities.account import Account
from standup_copilot.domain.entities.ingest_report import IngestLine, IngestReport
from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.presentation import web_helpers as wh

DAY = date(2026, 12, 1)


def _item(id: int, state: str = "open", **kw) -> TrackerItem:
    data = dict(id=id, type="action", summary=f"item {id}", owner="Leo",
                due_date="2026-12-04", state=state, first_seen=DAY, last_seen=DAY,
                source_quote="q", meeting_date=DAY)
    data.update(kw)
    return TrackerItem(**data)


D1, D2, D3 = date(2026, 11, 20), date(2026, 11, 28), date(2026, 12, 2)


def _rows():
    return wh.item_rows({
        "team-standup": [_item(1, owner="Priya", last_seen=D3, first_seen=D1),
                         _item(2, owner="arun", state="resolved", last_seen=D1)],
        "design-notes": [_item(1, owner="Arun", last_seen=D2, summary="Review mockups"),
                         _item(2, owner="", last_seen=D3, type="decision", due_date=None)],
    })


def test_item_rows_columns():
    row = [r for r in _rows() if r["item"] == "Review mockups"][0]
    assert row == {"date": D2, "meeting": "design-notes", "type": "action", "owners": ["Arun"],
                   "item": "Review mockups", "due": date(2026, 12, 4), "state": "open",
                   "first seen": DAY, "id": 1, "owner": "Arun",
                   "closed": None, "closed by": "", "said": "", "agent says done": ""}
    assert [r for r in _rows() if r["type"] == "decision"][0]["due"] is None


def test_item_rows_state_labels_and_unknown_due():
    rows = wh.item_rows({"m": [_item(1, state="resolved", due_date="unknown"),
                               _item(2, state="ignored", owner="Hari, Sam")]})
    assert [r["state"] for r in rows] == ["done", "ignored"]
    assert rows[0]["due"] is None and rows[1]["owners"] == ["Hari", "Sam"]


def test_pending_edits_only_changed_rows():
    before = wh.item_rows({"m": [_item(1, owner="Hari"), _item(2, owner="Sam"),
                                 _item(3), _item(4)]})
    after = [dict(r) for r in before]
    after[0]["owners"] = ["Hari", "Leo"]
    after[1]["due"] = datetime(2026, 12, 9, 0, 0)  # editors may hand back datetimes
    after[2]["state"] = "ignored"
    edits = wh.pending_edits(before, after)
    assert [(e["id"], e["owners"], e["due"], e["state"]) for e in edits] == [
        (1, ["Hari", "Leo"], date(2026, 12, 4), "open"),
        (2, ["Sam"], date(2026, 12, 9), "open"),
        (3, ["Leo"], date(2026, 12, 4), "ignored")]
    assert all(e["meeting"] == "m" for e in edits)


def test_pending_edits_done_maps_to_resolved_and_cleared_cells():
    before = wh.item_rows({"m": [_item(1)]})
    after = [dict(before[0], state="done", owners=None, due=float("nan"))]
    assert wh.pending_edits(before, after) == [
        {"meeting": "m", "id": 1, "owners": [], "due": None, "state": "resolved",
         "item": "item 1"}]


def test_pending_edits_accepts_a_dataframe():
    import pandas as pd
    before = wh.item_rows({"m": [_item(1)]})
    after = pd.DataFrame([dict(before[0], state="done")])
    assert [e["state"] for e in wh.pending_edits(before, after)] == ["resolved"]


def test_filter_default_newest_first():
    rows = wh.filter_item_rows(_rows())
    assert [r["date"] for r in rows] == [D3, D3, D2, D1]
    # same day: ordered by meeting name, so the order is stable
    assert [r["meeting"] for r in rows[:2]] == ["design-notes", "team-standup"]


def test_filter_oldest_first():
    rows = wh.filter_item_rows(_rows(), newest_first=False)
    assert [r["date"] for r in rows] == [D1, D2, D3, D3]
    assert [r["meeting"] for r in rows[2:]] == ["design-notes", "team-standup"]


def test_filter_by_owner_case_insensitive():
    rows = wh.filter_item_rows(_rows(), owners=["Arun"])
    assert {(r["meeting"], r["owner"]) for r in rows} == {
        ("design-notes", "Arun"), ("team-standup", "arun")}


def test_filter_unassigned_owner():
    rows = wh.filter_item_rows(_rows(), owners=[wh.UNASSIGNED])
    assert [r["type"] for r in rows] == ["decision"]


def test_filter_by_date_range_inclusive():
    rows = wh.filter_item_rows(_rows(), start=D2, end=D2)
    assert [r["item"] for r in rows] == ["Review mockups"]
    assert len(wh.filter_item_rows(_rows(), start=D2)) == 3
    assert len(wh.filter_item_rows(_rows(), end=D1)) == 1


def test_filter_by_meeting_and_open_only():
    rows = wh.filter_item_rows(_rows(), meetings=["team-standup"], open_only=True)
    assert [(r["meeting"], r["owner"]) for r in rows] == [("team-standup", "Priya")]


def test_item_owners_deduped_sorted_with_unassigned_last():
    assert wh.item_owners(_rows()) == ["Arun", "Priya", wh.UNASSIGNED]
    assert wh.item_owners([]) == []


def test_problem_rows_only_failed_and_pending():
    report = IngestReport([_line("k1:g1"), _line("k1:g2", outcome="failed"),
                           _line("k2:g3", outcome="pending"), _line("k2:g4", outcome="skipped")])
    rows = wh.problem_rows(report, EMAILS)
    assert [r["outcome"] for r in rows] == ["failed", "pending"]
    assert "authuser=b%40x.com#all/g3" in rows[1]["email"]


def _line(source_id, title="Standup", slug="s-standup", outcome="processed"):
    return IngestLine(source_id, slug, title, DAY, outcome, {}, None, None)


EMAILS = {"k1": "a@x.com", "k2": "b@x.com"}


def test_gmail_link_uses_account_email_encoded():
    assert wh.gmail_link(_line("k2:g99"), EMAILS) == \
        "https://mail.google.com/mail/?authuser=b%40x.com#all/g99"
    assert wh.gmail_link(_line("k1:g1", title=""), EMAILS).startswith(
        "https://mail.google.com/mail/?authuser=" + quote("a@x.com", safe=""))


def test_gmail_link_unknown_key_or_legacy_id_falls_back():
    fallback = "https://mail.google.com/mail/#all/g5"
    assert wh.gmail_link(_line("gone:g5"), EMAILS) == fallback
    assert wh.gmail_link(_line("g5"), EMAILS) == fallback
    assert wh.gmail_link(_line(""), EMAILS) == ""


def test_ingest_rows_have_account_and_link():
    report = IngestReport([_line("k1:g1"), _line("zz:g2"),
                           IngestLine("", "", "", None, "failed", {}, "x", None)])

    rows = wh.ingest_rows(report, EMAILS)

    assert [r["account"] for r in rows] == ["a@x.com", "", ""]
    assert rows[0]["email"] == "https://mail.google.com/mail/?authuser=a%40x.com#all/g1"
    assert rows[1]["email"] == "https://mail.google.com/mail/#all/g2"
    assert rows[2]["email"] == ""
    assert rows[0]["meeting"] == "s-standup"


def test_meeting_label_short_tag_uses_gmail_id_part():
    line = _line("k1:18c2f3a9b7d4e5f6", title="", slug="")
    assert wh.meeting_label(line) == "email …b7d4e5f6"
    assert wh.meeting_label(_line("18c2f3a9b7d4e5f6", title="", slug="x")) == \
        "x (email …b7d4e5f6)"


def test_account_rows():
    when = datetime(2026, 12, 1, 9, 30, tzinfo=timezone.utc)
    rows = wh.account_rows([
        Account(key="k1", email="a@x.com", last_fetched=when),
        Account(key="k2", email="b@x.com", status="needs_sign_in", last_error="expired")])
    assert rows[0] == {"key": "k1", "email": "a@x.com", "status": "ok",
                       "last fetched": "2026-12-01 09:30 UTC", "error": ""}
    assert rows[1]["status"] == "needs sign-in" and rows[1]["last fetched"] == "never"
    assert rows[1]["error"] == "expired"


def test_unknown_owner_counts_as_unassigned():
    rows = wh.item_rows({"m": [_item(1, owner="unknown"), _item(2, owner=" Unknown "),
                               _item(3, owner="Leo")]})
    assert wh.item_owners(rows) == ["Leo", wh.UNASSIGNED]
    assert len(wh.filter_item_rows(rows, owners=[wh.UNASSIGNED])) == 2


def test_projects_latest_first():
    assert wh.projects_by_latest(_rows()) == ["design-notes", "team-standup"]
    rows = wh.item_rows({"b": [_item(1, last_seen=D1)], "a": [_item(1, last_seen=D1)],
                         "c": [_item(1, last_seen=D2)]})
    assert wh.projects_by_latest(rows) == ["c", "a", "b"]


def test_project_title():
    assert wh.project_title("acme-standup") == "Acme Standup"


def test_names_from_emails():
    assert wh.names_from_emails(["sharon.joseph@x.com", "sjoseph1@gmail.com", "a_b-c@x.com"]) == [
        "Sharon Joseph", "Sjoseph1", "A B C"]


def test_mine_only_matches_any_of_my_names_inside_owner():
    rows = wh.item_rows({"m": [_item(1, owner="Sharon Joseph"),
                               _item(2, owner="Hari, sharon joseph"),
                               _item(3, owner="Leo"), _item(4, owner="unknown")]})
    mine = wh.filter_item_rows(rows, mine=["Sharon Joseph", " "])
    assert sorted(r["item"] for r in mine) == ["item 1", "item 2"]
    assert len(wh.filter_item_rows(rows, mine=[])) == 4  # no names: toggle can't filter


def test_owner_people_splits_shared_owners():
    assert wh.owner_people("Hari, Sheikh Md. Faysal") == ["Hari", "Sheikh Md. Faysal"]
    assert wh.owner_people("Midhun Prakash and Babu; Arun & Leo / Maya") == [
        "Midhun Prakash", "Babu", "Arun", "Leo", "Maya"]
    assert wh.owner_people("Muhammad Hossain (Hussain)") == ["Muhammad Hossain"]
    assert wh.owner_people("Alexandra Brandon") == ["Alexandra Brandon"]  # "and" inside a word
    assert wh.owner_people("unknown") == [] and wh.owner_people("") == []


def test_owner_filter_lists_individuals_and_matches_shared_items():
    rows = wh.item_rows({"m": [_item(1, owner="Hari, Sam"), _item(2, owner="sam"),
                               _item(3, owner="Leo and Hari"), _item(4, owner="")]})
    assert wh.item_owners(rows) == ["Hari", "Leo", "Sam", wh.UNASSIGNED]
    assert sorted(r["item"] for r in wh.filter_item_rows(rows, owners=["Hari"])) == [
        "item 1", "item 3"]
    assert sorted(r["item"] for r in wh.filter_item_rows(rows, owners=["Sam"])) == [
        "item 1", "item 2"]


def test_spelling_variants_are_one_person():
    rows = wh.item_rows({"m": [_item(1, owner="Mathumithaa V P"), _item(2, owner="Mathumithaa VP"),
                               _item(3, owner="Muhammad Hossain (Hussain)"),
                               _item(4, owner="muhammad hossain")]})
    assert wh.item_owners(rows) == ["Mathumithaa V P", "Muhammad Hossain"]
    assert len(wh.filter_item_rows(rows, owners=["Mathumithaa V P"])) == 2
    assert len(wh.filter_item_rows(rows, owners=["Muhammad Hossain"])) == 2


def test_mark_stuck_and_filter():
    rows = wh.item_rows({"m": [_item(1, last_seen=date(2026, 11, 20)),
                               _item(2, last_seen=date(2026, 11, 27)),
                               _item(3, last_seen=date(2026, 11, 20), state="resolved")]})
    held = [date(2026, 11, d) for d in (20, 23, 24, 25, 26, 27)]  # 5 after the 20th
    wh.mark_stuck(rows, {"m": held})
    assert [r["stuck"] for r in rows] == [True, False, False]
    assert [r["id"] for r in wh.filter_item_rows(rows, stuck_only=True)] == [1]
    assert wh.mark_stuck(wh.item_rows({"x": [_item(1)]}), {})[0]["stuck"] is False


def test_item_rows_show_how_it_was_closed():
    rows = wh.item_rows({"m": [_item(1, state="resolved", closed_on=D2, closed_by="agent",
                                     closed_quote="the export is live"),
                               _item(2, state="ignored", closed_on=D3, closed_by="you")]})
    assert [(r["state"], r["closed"], r["closed by"], r["said"]) for r in rows] == [
        ("done", D2, "agent", "the export is live"), ("ignored", D3, "you", "")]
