"""Week 3 fix A: a term that only comes from the e-mail header (the sender's address or domain)
does not describe the change. If nothing else is left to search for, a human must check."""

import pytest

from cia import config
from cia.graph import build_graph
from cia.tracing import Tracer
from tests.test_scenarios import FakeLLM

VAGUE = ("From: Vendor Relations <updates@vendor.example>\nSubject: Upcoming changes\n\n"
         "Some changes are planned for next quarter. Details will follow.\n")
VERDICT = {"status": "NOT_AFFECTED", "severity": "none", "reason": "not used", "evidence": []}


def parsed(terms, breaking=("the sync endpoint is removed",), deadline="2027-05-01"):
    return {"component": "vendor service", "change_type": "other", "summary": "changes coming",
            "search_terms": terms, "breaking_changes": list(breaking), "deadline": deadline}


@pytest.fixture(autouse=True)
def _no_trace_files(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "TRACES_DIR", tmp_path / "traces")


def run(terms, text=VAGUE):
    return build_graph(FakeLLM({"parse_notice": [parsed(terms)], "judge": [VERDICT]}),
                       Tracer("test", "synthetic")).invoke({"notice_text": text})


@pytest.mark.parametrize("terms", [["vendor.example"], ["updates@vendor.example"]])
def test_sender_only_terms_escalate_instead_of_all_clear(terms):
    final = run(terms)
    assert final.get("error") and "human" in final["error"]
    assert not final.get("verdicts")


def test_terms_from_the_body_are_kept():
    text = VAGUE + "The endpoint /v1/sync is retired; vendor.example/v1/sync stops on 1 May.\n"
    final = run(["vendor.example", "/v1/sync"], text)
    assert not final.get("error") and final["notice"].search_terms == ["vendor.example", "/v1/sync"]


def test_terms_not_in_the_notice_at_all_are_kept():
    # The model may add a function name it infers (e.g. "axios.get("): that is not a header term.
    final = run(["axios.get("], "From: a@b.example\n\naxios below 1.8.2 is vulnerable.\n")
    assert final["notice"].search_terms == ["axios.get("]


def test_package_named_like_the_sender_is_kept():
    text = "From: Nimbus AI <platform@nimbus-ai.example>\n\nnimbus-chat-3 shuts down.\n"
    final = run(["nimbus-chat-3", "nimbus-ai"], text)
    assert final["notice"].search_terms == ["nimbus-chat-3", "nimbus-ai"]


def test_announcement_with_nothing_concrete_escalates():
    final = build_graph(FakeLLM({"parse_notice": [parsed(["cloudhost"], breaking=(), deadline=None)],
                                 "judge": [VERDICT]}),
                        Tracer("test", "synthetic")).invoke({"notice_text": VAGUE})
    assert "a human must check" in final["error"] and not final.get("verdicts")


def test_concrete_change_without_a_date_is_still_judged():
    final = build_graph(FakeLLM({"parse_notice": [parsed(["/v1/charges"], deadline=None)],
                                 "judge": [VERDICT]}),
                        Tracer("test", "synthetic")).invoke({"notice_text": VAGUE})
    assert not final.get("error") and final["verdicts"]
