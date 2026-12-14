import json

import pytest

from agent import ledger
from agent.ledger import Decision


def _d(id, key, old, new, date="2026-11-01", status="confirmed", confirmed_by="Priya (client PO)", reason="r"):
    return Decision(id=id, date=date, call_id=f"call-{date}", key=key, file="lib/l10n/app_en.arb",
                    old=old, new=new, reason=reason, requested_by="Client", confirmed_by=confirmed_by,
                    status=status, source_quote="q")


@pytest.fixture
def log(tmp_path):
    p = tmp_path / "decisions.jsonl"
    ledger.append(p, _d("D-0001", "onboardingTitle", "Hello", "Welcome", date="2026-10-02"))
    ledger.append(p, _d("D-0003", "onboardingTitle", "Welcome", "Start your journey", date="2026-11-12",
                        reason="Client felt Welcome was too generic"))
    ledger.append(p, _d("D-0004", "ctaGetStarted", "Get started", "Begin", date="2026-11-20"))
    return p


def test_next_id_increments(log):
    assert ledger.next_id(log) == "D-0005"


def test_next_id_empty(tmp_path):
    assert ledger.next_id(tmp_path / "none.jsonl") == "D-0001"


def test_reverts_detected(log):
    h = ledger.key_history(log, "onboardingTitle", proposed="Welcome")
    assert h["current"] == "Start your journey"
    assert h["reverts"] == "D-0003"  # going back to Welcome undoes D-0003
    assert [e["id"] for e in h["entries"]] == ["D-0001", "D-0003"]


def test_no_revert_for_new_text(log):
    assert ledger.key_history(log, "onboardingTitle", proposed="Your path starts here")["reverts"] is None


def test_unknown_key_has_no_history(log):
    h = ledger.key_history(log, "nope", proposed="x")
    assert h["entries"] == [] and h["current"] is None and h["reverts"] is None


def test_search_by_reason_word(log):
    assert [d.id for d in ledger.search(log, "generic")] == ["D-0003"]


def test_search_by_key_and_date(log):
    assert [d.id for d in ledger.search(log, "onboardingTitle", since="2026-11-01")] == ["D-0003"]


def test_append_only(log):
    before = log.read_text().splitlines()
    ledger.append(log, _d("D-0005", "ctaGetStarted", "Begin", "Let's go"))
    after = log.read_text().splitlines()
    assert after[:3] == before and len(after) == 4
    assert json.loads(after[-1])["applied"] is False


def test_search_finds_decisions_by_status(tmp_path):
    # Week 3 (found by the Haiku repeats on A08): "which changes are pending?" found nothing, because the status
    # field wasn't searched.
    p = tmp_path / "decisions.jsonl"
    ledger.append(p, _d("D-0001", "a", "x", "y"))
    ledger.append(p, _d("D-0002", "b", "x", "y", status="pending", confirmed_by=None))
    assert [d.id for d in ledger.search(p, "pending")] == ["D-0002"]
