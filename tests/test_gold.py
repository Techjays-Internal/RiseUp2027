"""The gold set is the scorer's ruler, so it gets checked like code."""

from collections import Counter
from datetime import date

from triage.cli import DEFAULT_GOLD
from triage.evaluate import load_gold


def test_gold_loads_with_unique_ids():
    cases = load_gold(DEFAULT_GOLD)
    ids = [c.mail.id for c in cases]
    assert len(ids) == len(set(ids)) == 15


def test_every_intent_is_represented():
    intents = Counter(c.gold.intent for c in load_gold(DEFAULT_GOLD))
    assert set(intents) == {"new_order", "order_change", "quote_request", "delivery_issue",
                            "billing_query", "other", "not_actionable"}


def test_requested_dates_are_iso_and_not_before_the_mail():
    for case in load_gold(DEFAULT_GOLD):
        if case.gold.requested_date:
            assert date.fromisoformat(case.gold.requested_date) >= case.mail.received_at.date()


def test_not_actionable_mails_leave_the_action_fields_empty():
    for case in load_gold(DEFAULT_GOLD):
        g = case.gold
        if g.intent == "not_actionable":
            assert g.urgency == "low"
            assert not (g.po_number or g.reference or g.items or g.requested_date)
