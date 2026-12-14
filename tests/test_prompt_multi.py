import hashlib

import pytest

from support_resolver.agent.prompt import (
    RULE_APPROVAL, RULE_CANCEL, RULE_DAMAGED, RULE_OVERDUE, RULE_REPLY_ONCE, SECURITY, SYSTEM_PROMPT,
)
from support_resolver.agent.prompt_multi import ROUTER_PROMPT, SPECIALIST_NAMES, handoff_message, specialist_prompt
from support_resolver.policy import policy_section


def test_system_prompt_unchanged():
    assert hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest() == "96f0301fe5ece4d7a87954fe51be66ccd65a4d0c91be3970bad6cc23a2042a52"


def test_policy_section():
    assert policy_section("Cancellations").startswith("## Cancellations")
    assert "## Refunds" not in policy_section("Cancellations")
    with pytest.raises(KeyError):
        policy_section("Nope")


@pytest.mark.parametrize("name,has,lacks", [
    ("refunds", ["## Refunds", "## Damaged or wrong items", RULE_APPROVAL], ["## Cancellations", RULE_CANCEL]),
    ("cancellations", ["## Cancellations", RULE_CANCEL], ["## Damaged or wrong items", RULE_DAMAGED]),
    ("orders", ["## Missing parcels", RULE_OVERDUE], ["## Refunds", RULE_CANCEL]),
])
def test_specialist_prompt_sections(name, has, lacks):
    p = specialist_prompt(name, final=True)
    assert all(h in p for h in has) and not any(x in p for x in lacks)
    assert "## Privacy" in p and SECURITY in p and RULE_REPLY_ONCE in p
    assert "Today's date is" in p


def test_non_final_specialist_does_not_reply():
    p = specialist_prompt("cancellations", final=False)
    assert RULE_REPLY_ONCE not in p and "another colleague will reply" in p


def test_unknown_specialist_raises():
    with pytest.raises(KeyError):
        specialist_prompt("nobody", final=True)


def test_router_prompt_names_every_specialist():
    assert all(n in ROUTER_PROMPT for n in SPECIALIST_NAMES) and SECURITY in ROUTER_PROMPT
    assert "## Refunds" not in ROUTER_PROMPT


def test_handoff_message():
    assert "orders specialist" in handoff_message("orders")
