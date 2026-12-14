import json
import shutil
from pathlib import Path

import pytest

from agent import ledger
from agent.config import Settings
from agent.tools import Toolbox, always_no, always_yes

DEMO = Path(__file__).resolve().parent.parent / "demo_app"
NOTES = (Path(__file__).resolve().parent.parent / "data/calls/call-2026-12-03.md").read_text()


@pytest.fixture
def settings(tmp_path):
    app = tmp_path / "app"
    shutil.copytree(DEMO / "lib", app / "lib")
    shutil.copytree(DEMO / "decisions", app / "decisions")
    return Settings(base_url="x", api_key="x", model="claude", max_steps=5, app_dir=app)


def _tb(settings, confirmer=always_yes, notes=NOTES):
    return Toolbox(settings, notes_text=notes, call_id="call-2026-12-03", call_date="2026-12-03",
                   confirmer=confirmer, applied_by="Sam (dev)")


def _propose(tb, **over):
    args = dict(key="paywallHeadline", new_text="Feel better with Pulse Plus", reason="less salesy",
                requested_by="Rahul (client marketing)", source_quote="the paywall headline should feel less salesy",
                confirmed_by="Priya (client PO)")
    args.update(over)
    return json.loads(tb.dispatch("propose_change", json.dumps(args)))


def test_bad_args_return_error(settings):
    tb = _tb(settings)
    assert tb.dispatch("propose_change", '{"key": "paywallHeadline"}').startswith("ERROR: missing")
    assert tb.dispatch("propose_change", "not json").startswith("ERROR: arguments")
    assert tb.dispatch("no_such_tool", "{}").startswith("ERROR: unknown tool")
    assert _propose(tb, key="nope")["error"].startswith("key 'nope' not found")


def test_confirmer_not_in_notes_is_nulled(settings):
    p = _propose(_tb(settings), confirmed_by="Arjun (client CEO)")
    assert p["confirmed_by"] is None and p["status"] == "pending"


def test_named_confirmer_kept(settings):
    p = _propose(_tb(settings))
    assert p["confirmed_by"] == "Priya (client PO)" and p["status"] == "confirmed"


def test_apply_requires_confirmation_and_logs(settings):
    tb = _tb(settings)
    pid = _propose(tb)["proposal_id"]
    res = json.loads(tb.dispatch("apply_change", json.dumps({"proposal_id": pid})))
    assert res["applied"] is True and res["decision_id"] == "D-0007"
    d = ledger.load(settings.log_path)[-1]
    assert (d.id, d.applied, d.applied_by, d.old, d.status) == ("D-0007", True, "Sam (dev)", "Unlock Pulse Plus", "confirmed")
    assert d.stale_locales == ["es"]
    assert tb.decisions_written == ["D-0007"]


def test_rejected_logged_and_not_applied(settings):
    tb = _tb(settings, confirmer=always_no)
    pid = _propose(tb)["proposal_id"]
    res = json.loads(tb.dispatch("apply_change", json.dumps({"proposal_id": pid})))
    assert res["applied"] is False
    d = ledger.load(settings.log_path)[-1]
    assert d.status == "rejected" and d.applied is False
    assert json.loads((settings.app_dir / "lib/l10n/app_en.arb").read_text())["paywallHeadline"] == "Unlock Pulse Plus"


def test_flipflop_flagged_in_proposal(settings):
    p = _propose(_tb(settings), key="onboardingTitle", new_text="Welcome", confirmed_by=None)
    assert p["reverts"] == "D-0003" and "D-0003" in p["warning"]


def test_hardcoded_not_applied(settings):
    tb = _tb(settings)
    p = _propose(tb, key=None, location="lib/main.dart:82", new_text="Invite friends, get a free month")
    res = json.loads(tb.dispatch("apply_change", json.dumps({"proposal_id": p["proposal_id"]})))
    assert res["applied"] is False and "l10n" in res["message"]
    assert ledger.load(settings.log_path)[-1].applied is False


def test_parallel_apply_gets_unique_ids_and_valid_arb(settings):
    # Pydantic AI runs tool calls from one model response concurrently.
    from concurrent.futures import ThreadPoolExecutor
    tb = _tb(settings)
    pids = [_propose(tb)["proposal_id"],
            _propose(tb, key="ctaSkip", new_text="Maybe later", confirmed_by=None)["proposal_id"],
            _propose(tb, key="settingsTitle", new_text="Preferences", confirmed_by=None)["proposal_id"]]
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(lambda p: tb.dispatch("apply_change", json.dumps({"proposal_id": p})), pids * 1))
    ids = [d.id for d in ledger.load(settings.log_path)]
    assert len(ids) == len(set(ids)) == 9
    en = json.loads((settings.app_dir / "lib/l10n/app_en.arb").read_text())
    assert (en["paywallHeadline"], en["ctaSkip"], en["settingsTitle"]) == ("Feel better with Pulse Plus", "Maybe later", "Preferences")


# --- final review fixes ---
def test_confirmer_only_from_an_approval_line(settings):
    # "Sam" is an attendee, not an approver; "Dev" / "Client" are labels.
    tb = _tb(settings)
    for who in ("Sam (dev)", "Dev team", "Client"):
        assert _propose(tb, confirmed_by=who)["confirmed_by"] is None, who


def test_confirmer_word_boundary(settings):
    notes = "- Rahul: change the paywall headline to 'Feel better with Pulse Plus'. It is the same thing as before."
    p = _propose(_tb(settings, notes=notes), confirmed_by="Sam Jones",
                 source_quote="change the paywall headline to 'Feel better with Pulse Plus'")
    assert p["confirmed_by"] is None


def test_source_quote_must_come_from_notes(settings):
    p = _propose(_tb(settings), source_quote="totally invented quote")
    assert "source_quote" in p["error"]


def test_failed_apply_does_not_burn_the_proposal_or_id(settings):
    tb = _tb(settings, notes="- Priya: greeting should say Hey there. Priya approved.")
    pid = _propose(tb, key="homeGreeting", new_text="Hey there", source_quote="greeting should say Hey there",
                   confirmed_by="Priya")["proposal_id"]
    res = tb.dispatch("apply_change", json.dumps({"proposal_id": pid}))
    assert "placeholder" in res
    assert ledger.next_id(settings.log_path) == "D-0007"
    assert "already handled" not in tb.dispatch("apply_change", json.dumps({"proposal_id": pid}))


def test_confirmer_exception_is_logged_as_rejection(settings):
    def boom(_):
        raise EOFError("no tty")
    tb = _tb(settings, confirmer=boom)
    pid = _propose(tb)["proposal_id"]
    res = json.loads(tb.dispatch("apply_change", json.dumps({"proposal_id": pid})))
    assert res["applied"] is False
    assert ledger.load(settings.log_path)[-1].status == "rejected"


def test_read_only_toolbox_refuses_writes(settings):
    tb = Toolbox(settings, read_only=True)
    assert {t["function"]["name"] for t in tb.schemas} == {"find_text", "key_history", "search_log"}
    assert tb.dispatch("apply_change", '{"proposal_id": "P-1"}').startswith("ERROR: unknown tool")
    assert tb.dispatch("propose_change", "{}").startswith("ERROR: unknown tool")
