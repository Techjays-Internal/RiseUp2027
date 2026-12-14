"""Case-mode options per skill (support_agent/skills/*/case.py).

The property that matters: whatever a case module offers for an order, the existing write tool accepts,
with the outcome (done or pending approval, amount) the option announced. Then spot checks on the
documented scenario orders.
"""

from __future__ import annotations

import json
import re
from dataclasses import replace

import pytest

from support_agent.case.model import Option, SkillCase
from support_agent.skills.billing import case as billing_case
from support_agent.skills.billing.tools import TOOLS as BILLING_TOOLS
from support_agent.skills.cancel_modify import case as cancel_case
from support_agent.skills.cancel_modify.tools import TOOLS as CANCEL_TOOLS
from support_agent.skills.claims import case as claims_case
from support_agent.skills.claims.tools import TOOLS as CLAIMS_TOOLS
from support_agent.skills.delivery import case as delivery_case
from support_agent.skills.delivery.tools import TOOLS as DELIVERY_TOOLS
from support_agent.skills.returns import case as returns_case
from support_agent.skills.returns.tools import TOOLS as RETURNS_TOOLS
from support_agent.store.database import connect
from support_agent.store.seed import CLAIM_ORDERS, ORDERS, SCENARIO_ORDERS, seed
from support_agent.tools.guards import owned_order

from .conftest import TODAY, read_all_evidence

CASES = {"returns": returns_case, "delivery": delivery_case, "cancel_modify": cancel_case,
         "billing": billing_case, "claims": claims_case}
TOOLS = {"returns": RETURNS_TOOLS, "delivery": DELIVERY_TOOLS, "cancel_modify": CANCEL_TOOLS,
         "billing": BILLING_TOOLS, "claims": CLAIMS_TOOLS}
OWNERS = {row[0]: row[1] for row in (*ORDERS, *SCENARIO_ORDERS, *CLAIM_ORDERS)}  # every scenario order, A1001-A1025
CLAIMS = sorted(row[0] for row in CLAIM_ORDERS)  # their claim options only exist once the evidence is read
REVIEW_SUMMARY = "Proof of delivery and the claim history were read; a person should decide this one."
SAMPLE_ADDRESS = "27 Garden Street, Mysuru 570001"
OPTION_ID = re.compile(r"^(returns|delivery|cancel_modify|billing|claims)\.[a-z_]+(\.[a-z_]+)?$")

# What each option must leave in the actions table: option ID prefix -> action name.
RECORDED = {"returns.refund": "refund", "returns.exchange": "exchange",
            "delivery.investigate": "investigate_delivery", "cancel_modify.cancel": "cancel",
            "cancel_modify.change_address": "change_address", "billing.refund_duplicate": "refund_duplicate",
            "billing.investigate_payment": "investigate_payment", "claims.reship": "claim_reship",
            "claims.refund": "claim_refund", "claims.review": "claim_review"}


def build(session, order_id: str) -> dict[str, SkillCase]:
    """Every skill's case for one scenario order, as its owner."""
    session.verified_customer_id = OWNERS[order_id]
    order, err = owned_order(session, order_id)
    assert err is None
    return {name: module.build(session, order) for name, module in CASES.items()}


def options(session, order_id: str) -> dict[str, Option]:
    return {o.id: o for case in build(session, order_id).values() for o in case.options}


def lines(session, order_id: str, skill: str) -> str:
    return " | ".join(build(session, order_id)[skill].not_available)


def carry_out(session, order_id: str, option: Option) -> dict:
    """What `act` does: the named tool's own arg model and handler, nothing in between."""
    spec = next(t for t in TOOLS[option.skill] if t.name == option.tool)
    assert spec.writes, f"{option.id} names a read tool"
    raw = {"order_id": order_id, **option.args}
    if "note" in spec.args.model_fields:
        raw["note"] = "test"
    for name in option.requires:
        raw[name] = {"new_address": SAMPLE_ADDRESS, "note": REVIEW_SUMMARY}[name]
    return spec.fn(session, spec.args.model_validate(raw))


def actions(session, order_id: str) -> list[dict]:
    with connect(session.db_path) as conn:
        return [dict(r) for r in conn.execute(
            "SELECT action, status, amount, run_id FROM actions WHERE order_id = ? ORDER BY id", (order_id,))]


# --- the key property -------------------------------------------------------------------------------

@pytest.mark.parametrize("order_id", sorted(OWNERS))
def test_every_option_offered_is_accepted_by_its_handler(session, tmp_path, order_id):
    if order_id in CLAIMS:
        session.verified_customer_id = OWNERS[order_id]
        read_all_evidence(session, order_id)
    offered = options(session, order_id)
    assert order_id not in CLAIMS or "claims.review" in offered
    for n, option in enumerate(offered.values()):
        db = tmp_path / f"{order_id}-{n}.db"  # a fresh store per option: options exclude each other
        seed(db, TODAY, filler=False)
        s = replace(session, db_path=db, verified_customer_id=OWNERS[order_id])
        if order_id in CLAIMS:  # the fresh store has no record of the evidence being read
            read_all_evidence(s, order_id)
        before = actions(s, order_id)

        result = carry_out(s, order_id, option)

        assert result.get("ok") is True, f"{option.id}: {result}"
        assert not result.get("already_resolved"), f"{option.id} was offered but did nothing"
        new = actions(s, order_id)[len(before):]
        assert len(new) == 1, f"{option.id} recorded {new}"
        action_key = next(k for k in RECORDED if option.id.startswith(k))
        assert new[0]["action"] == RECORDED[action_key]
        assert new[0]["status"] == ("pending_approval" if option.needs_approval else "done"), option.id
        assert new[0]["amount"] == option.amount_inr, option.id


def test_scenario_orders_offer_something_overall(session):
    """Guards the property above against passing because nothing was offered."""
    for order_id in CLAIMS:
        session.verified_customer_id = OWNERS[order_id]
        read_all_evidence(session, order_id)
    offered = {oid: set(options(session, oid)) for oid in OWNERS}
    assert sum(len(ids) for ids in offered.values()) >= 20
    assert {i.rsplit(".", 1)[0] if i.count(".") == 2 else i for ids in offered.values() for i in ids} == set(RECORDED)


def test_building_a_case_changes_nothing(session):
    def snapshot():
        with connect(session.db_path) as conn:
            return ([tuple(r) for r in conn.execute("SELECT * FROM actions ORDER BY id")],
                    [tuple(r) for r in conn.execute("SELECT * FROM orders ORDER BY id")])
    before = snapshot()
    for order_id in OWNERS:
        build(session, order_id)
    assert snapshot() == before


# --- shape ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("order_id", sorted(OWNERS))
def test_ids_facts_and_public_shape(session, order_id):
    cases = build(session, order_id)
    all_options = [o for case in cases.values() for o in case.options]
    assert len({o.id for o in all_options}) == len(all_options)
    for skill, case in cases.items():
        json.dumps(case.facts)  # JSON-serialisable
        assert all(isinstance(line, str) and line for line in case.not_available + case.guidance)
        for o in case.options:
            assert OPTION_ID.match(o.id), o.id
            assert o.skill == skill and o.id.startswith(skill + ".")
            assert o.summary and o.when and o.rule_ids
            public = o.public()
            assert "tool" not in public and "args" not in public
            assert "order_id" not in o.args and "note" not in o.args and "new_address" not in o.args
            json.dumps(public)
        if skill == "claims" and order_id not in CLAIMS:
            assert case == SkillCase(), "claims must add nothing to an order without evidence"
        elif not case.options and skill != "billing":
            assert case.not_available, f"{skill} offers nothing for {order_id} and does not say why"


def test_option_ids_are_stable_across_builds(session):
    assert list(options(session, "A1002")) == list(options(session, "A1002"))


# --- returns ----------------------------------------------------------------------------------------

def test_defective_in_stock_offers_exchange_and_no_refund(session):
    ids = set(options(session, "A1001"))
    assert "returns.exchange.defective" in ids
    assert not any(i.startswith("returns.refund") for i in ids)
    assert "R4" in lines(session, "A1001", "returns")  # and says the refund is not on offer


def test_defective_out_of_stock_offers_refund(session):
    ids = set(options(session, "A1007"))
    assert "returns.refund.defective" in ids and "returns.exchange.defective" not in ids


def test_opened_electronics_past_window_offers_nothing_for_change_of_mind(session):
    offered = options(session, "A1005")
    assert not any(o.args.get("reason") in ("changed_mind", "wrong_size") for o in offered.values())
    refusal = [line for line in build(session, "A1005")["returns"].not_available if "change of mind" in line]
    assert len(refusal) == 1 and "R2" in refusal[0] and "7-day" in refusal[0]


def test_unopened_offers_refund_and_exchange_once(session):
    ids = {i for i in options(session, "A1002") if i.startswith("returns.")}
    # wrong size and change of mind get the same answer here, so they are one situation, not two
    assert ids == {"returns.refund.changed_mind", "returns.exchange.changed_mind", "returns.exchange.defective"}


def test_options_with_a_time_limit_say_their_last_day(session):
    unopened = options(session, "A1002")  # delivered 2026-11-21, unopened: 30-day window
    assert unopened["returns.refund.changed_mind"].until == "2026-12-21"
    assert unopened["returns.refund.changed_mind"].public()["until"] == "2026-12-21"
    assert unopened["returns.exchange.defective"].until == "2027-11-21"  # 1-year defect cover
    kurta = options(session, "A1003")  # clothing delivered 2026-11-19: refund 15 days, size exchange 30
    assert kurta["returns.refund.wrong_size"].until == "2026-12-04"
    assert kurta["returns.exchange.wrong_size"].until == "2026-12-19"
    assert "until" not in options(session, "A1010").get("cancel_modify.cancel").public()


def test_clothing_distinguishes_wrong_size_from_change_of_mind(session):
    ids = {i for i in options(session, "A1003") if i.startswith("returns.")}  # day 12
    assert {"returns.exchange.wrong_size", "returns.refund.wrong_size", "returns.refund.changed_mind"} <= ids
    assert "returns.exchange.changed_mind" not in ids
    late = {i for i in options(session, "A1006") if i.startswith("returns.")}  # day 20
    assert "returns.exchange.wrong_size" in late and not any(i.startswith("returns.refund") and
                                                             "defective" not in i for i in late)
    assert "R3" in lines(session, "A1006", "returns")
    assert any("size" in g for g in build(session, "A1003")["returns"].guidance)


def test_refund_over_the_limit_is_marked_needs_approval(session):
    refund = options(session, "A1008")["returns.refund.changed_mind"]
    assert refund.needs_approval and refund.amount_inr == 6499 and "R5" in refund.rule_ids
    assert refund.public()["needs_approval"] is True
    assert any("approval" in g for g in build(session, "A1008")["returns"].guidance)
    small = options(session, "A1004")["returns.refund.changed_mind"]
    assert not small.needs_approval and small.amount_inr == 1499


def test_returns_only_for_delivered_orders(session):
    for order_id in ("A1010", "A1011", "A1013"):
        case = build(session, order_id)["returns"]
        assert case.options == [] and len(case.not_available) == 1


# --- delivery ---------------------------------------------------------------------------------------

def test_late_parcel_offers_investigation_on_time_does_not(session):
    assert "delivery.investigate.delayed" in options(session, "A1013")
    on_time = build(session, "A1011")["delivery"]
    assert on_time.options == []
    assert any("D2" in line for line in on_time.not_available)


def test_delivery_facts_are_the_shipment(session):
    late = build(session, "A1013")["delivery"].facts
    assert late["courier"] == "Delhivery" and late["days_past_expected"] == 5 and late["tracking_no"]
    assert "ok" not in late
    unshipped = build(session, "A1010")["delivery"]
    assert unshipped.facts["shipped"] is False and unshipped.options == []


def test_recent_delivery_can_be_reported_missing_old_one_cannot(session):
    assert "delivery.investigate.not_received" in options(session, "A1009")  # delivered 3 days ago
    old = build(session, "A1001")["delivery"]  # delivered 19 days ago
    assert old.options == [] and any("D3" in line for line in old.not_available)


# --- cancel / modify --------------------------------------------------------------------------------

def test_shipped_order_offers_no_cancel_and_no_address_change(session):
    case = build(session, "A1011")["cancel_modify"]
    assert case.options == []
    text = " | ".join(case.not_available)
    assert "C1" in text and "C3" in text and "skill" not in text


def test_unshipped_prepaid_order_offers_cancel_and_address_change(session):
    offered = options(session, "A1010")
    cancel, address = offered["cancel_modify.cancel"], offered["cancel_modify.change_address"]
    assert cancel.amount_inr == 1199 and not cancel.needs_approval and cancel.args == {}
    assert address.requires == ("new_address",) and address.public()["requires"] == ["new_address"]


def test_cancel_cod_refunds_nothing_and_large_refund_needs_approval(session):
    assert options(session, "A1012")["cancel_modify.cancel"].amount_inr == 0
    big = options(session, "A1014")["cancel_modify.cancel"]
    assert big.needs_approval and big.amount_inr == 5999 and "P2" in big.rule_ids


def test_address_change_keeps_cancel_open_and_cancel_closes_both(session):
    carry_out(session, "A1010", options(session, "A1010")["cancel_modify.change_address"])
    after_change = options(session, "A1010")
    assert {"cancel_modify.cancel", "cancel_modify.change_address"} <= set(after_change)
    carry_out(session, "A1010", after_change["cancel_modify.cancel"])
    assert not any(i.startswith("cancel_modify.") for i in options(session, "A1010"))


# --- billing ----------------------------------------------------------------------------------------

def test_duplicate_charge_offers_refund_single_charge_does_not(session):
    dup = options(session, "A1015")["billing.refund_duplicate"]
    assert dup.amount_inr == 1899 and not dup.needs_approval
    assert "billing.refund_duplicate" not in options(session, "A1010")
    assert "B4" in lines(session, "A1010", "billing")
    big = options(session, "A1019")["billing.refund_duplicate"]
    assert big.needs_approval and big.amount_inr == 5999


def test_duplicate_refund_is_offered_once_and_leaves_returns_open(session):
    carry_out(session, "A1015", options(session, "A1015")["billing.refund_duplicate"])
    after = options(session, "A1015")
    assert "billing.refund_duplicate" not in after
    assert "B1" in lines(session, "A1015", "billing")
    assert any(i.startswith("returns.") for i in after)  # a correction, not a resolution


def test_failed_payment_past_the_bank_window_offers_investigation_once(session):
    offered = options(session, "A1016")
    assert "billing.investigate_payment" in offered and "billing.refund_duplicate" not in offered
    carry_out(session, "A1016", offered["billing.investigate_payment"])
    assert "billing.investigate_payment" not in options(session, "A1016")
    assert "already open" in lines(session, "A1016", "billing")


def test_billing_facts_are_the_payment_records(session):
    facts = build(session, "A1015")["billing"].facts
    assert len(facts["payments"]) == 2 and facts["charged_more_than_order_inr"] == 1899
    pending = build(session, "A1018")["billing"]
    assert pending.facts["refunds"][0]["status"] == "pending_approval"
    assert any("not refunded yet" in g for g in pending.guidance)


# --- one resolution per order -----------------------------------------------------------------------

@pytest.mark.parametrize("order_id", ["A1017", "A1018"])
def test_resolved_order_offers_no_closing_action(session, order_id):
    cases = build(session, order_id)
    for skill in ("returns", "delivery", "cancel_modify"):
        assert cases[skill].options == []
        assert any("already has a resolution" in line for line in cases[skill].not_available)


def test_options_disappear_after_a_resolution(session):
    offered = options(session, "A1009")
    carry_out(session, "A1009", offered["delivery.investigate.not_received"])
    left = set(options(session, "A1009"))
    assert not any(i.startswith(("returns.", "delivery.", "cancel_modify.")) for i in left)
