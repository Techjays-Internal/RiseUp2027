"""Offline tests: the hotel rules, the policy guard, and that every eval case agrees with the rules."""

import json

import pytest

from hotel_agent import policy
from hotel_agent.config import ROOT
from hotel_agent.desk import HotelDesk
from hotel_agent.schemas import LogTicketArgs
from hotel_agent.store import HotelData, TicketStore, parse_time

DATA = HotelData()


def decide(guest_id, issue_code, now, requested_manager=False, store=None):
    store = store or TicketStore.from_seed()
    guest = DATA.guest_by_id(guest_id)
    return policy.decide(guest, store.for_stay(guest_id, guest["stay_id"]), DATA.issues[issue_code],
                         requested_manager, parse_time(now))


def test_new_in_house_is_p2_no_escalation():
    d = decide("G105", "room_not_clean", "2026-12-07T16:00")
    assert (d.ticket_type, d.severity, d.escalate_to) == ("new", "P2", "none")
    assert d.due_by == "2026-12-07T16:30"


def test_checked_out_member_is_p3_but_gold_is_p2():
    assert decide("G106", "wrong_charge", "2026-12-07T11:00").severity == "P3"
    assert decide("G107", "refund_not_received", "2026-12-07T11:00").severity == "P2"


def test_follow_up_within_fix_time():
    d = decide("G101", "no_hot_water", "2026-12-07T10:15")
    assert (d.ticket_type, d.linked_ticket_id, d.severity, d.escalate_to) == ("follow_up", "LKV-0101", "P2", "none")


def test_overdue_after_fix_time():
    d = decide("G101", "no_hot_water", "2026-12-07T12:15")
    assert (d.ticket_type, d.severity, d.escalate_to) == ("overdue", "P1", "duty_manager")
    assert d.compensation == "Room change + complimentary breakfast"


def test_reopened_after_resolved():
    d = decide("G102", "ac_not_working", "2026-12-07T18:00")
    assert (d.ticket_type, d.linked_ticket_id, d.escalate_to) == ("reopened", "LKV-0102", "duty_manager")


def test_third_report_is_repeat():
    d = decide("G103", "room_not_clean", "2026-12-07T09:00")
    assert (d.ticket_type, d.severity, d.escalate_to, d.compensation) == ("repeat", "P1", "duty_manager", "Duty Manager to decide")


def test_different_issue_is_new():
    assert decide("G104", "food_service", "2026-12-07T20:30").ticket_type == "new"  # G104 only has a wifi ticket


def test_safety_and_other_and_manager_request():
    assert decide("G105", "safety_incident", "2026-12-07T08:10").escalate_to == "general_manager"
    assert decide("G106", "other", "2026-12-07T12:00").escalate_to == "duty_manager"
    assert decide("G109", "food_service", "2026-12-07T21:15", requested_manager=True).escalate_to == "duty_manager"


def test_find_guest_by_id_or_room():
    assert DATA.find_guest("g101")["guest_id"] == "G101"
    assert DATA.find_guest("room 304")["guest_id"] == "G101"
    assert DATA.find_guest("220") is None  # G106 has checked out; room lookups only match in-house guests
    assert DATA.find_guest("999") is None


def _args(**overrides):
    base = dict(guest_id="G101", issue_code="no_hot_water", ticket_type="overdue", linked_ticket_id="LKV-0101",
                severity="P1", escalate_to="duty_manager", guest_requested_manager=False,
                reply="Dear Mr Kumar, we are very sorry. The Duty Manager will call you in 15 minutes.")
    return LogTicketArgs(**{**base, **overrides})


def test_log_ticket_rejects_policy_violation_and_explains():
    desk = HotelDesk(TicketStore.from_seed(), parse_time("2026-12-07T12:15"))
    out = desk.log_ticket(_args(ticket_type="new", severity="P2", escalate_to="none"))
    assert "REJECTED" in out["error"]
    assert "ticket_type should be 'overdue'" in out["error"] and "severity should be 'P1'" in out["error"]
    assert desk.logged_ticket is None


def test_log_ticket_updates_existing_ticket_and_blocks_second_log():
    store = TicketStore.from_seed()
    desk = HotelDesk(store, parse_time("2026-12-07T12:15"))
    out = desk.log_ticket(_args())
    assert out["logged"] and out["ticket"]["ticket_id"] == "LKV-0101"
    assert store.get("LKV-0101")["reports"] == 2 and store.get("LKV-0101")["escalate_to"] == "duty_manager"
    assert "already logged" in desk.log_ticket(_args())["error"]


def test_new_ticket_gets_next_id():
    store = TicketStore.from_seed()
    desk = HotelDesk(store, parse_time("2026-12-07T14:00"))
    out = desk.log_ticket(_args(guest_id="G104", issue_code="ac_not_working", ticket_type="new",
                                linked_ticket_id=None, severity="P2", escalate_to="none"))
    assert out["ticket"]["ticket_id"] == "LKV-0105" and out["ticket"]["department"] == "Engineering"


CASES = json.loads((ROOT / "evals" / "cases.json").read_text())["cases"]


@pytest.mark.parametrize("case", [c for c in CASES if c["expected"]["ticket_logged"]], ids=lambda c: c["id"])
def test_eval_case_expectations_match_policy(case):
    """Guards the golden set against typos: each expected answer must follow from the written rules."""
    exp = case["expected"]
    guest = DATA.find_guest(case["guest_ref"])
    store = TicketStore.from_seed()
    d = policy.decide(guest, store.for_stay(guest["guest_id"], guest["stay_id"]), DATA.issues[exp["issue_code"]],
                      "manager" in case["complaint"].lower(), parse_time(case["now"]))
    assert d.ticket_type == exp["ticket_type"]
    assert d.severity == exp["severity"]
    assert d.escalate_to == exp["escalate_to"]
    assert DATA.issues[exp["issue_code"]]["department"] == exp["department"]
    if "linked_ticket_id" in exp:
        assert d.linked_ticket_id == exp["linked_ticket_id"]
