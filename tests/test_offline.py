"""Offline tests: no model, no data. Masking, the rules baselines, answer parsing, metrics.

    python -m pytest tests -q
"""
import pytest

from evals.run_evals import at_most_mattered, auc, facts, prf
from pipeline import steps as S
from pipeline.llm import LocalLLM, option_probs
from pipeline.mask import mask_text, org_code
from pipeline.run import mask_email


def test_mask_removes_contacts_keeps_load_numbers():
    t = ("Hi Sam, trailer 5916 at Plant A is full, PO 4500123. Call (555) 214-7788, mail dana@acme.com, "
         "see https://acme.com/x. Remit to 1200 N Industrial Blvd. Thanks, Dana Ruiz")
    m = mask_text(t, "acme.com")
    for gone in ("Sam", "214-7788", "dana@", "https", "1200 N Industrial", "Dana Ruiz", "acme"):
        assert gone not in m, gone
    for kept in ("5916", "4500123", "Plant A", "is full"):
        assert kept in m


def test_mask_email_hides_sender_but_keeps_it_stable():
    e = mask_email({"from": "ap@acme.com", "subject": "Invoice INV-1 from ACME", "body": "Hi Jo", "files": ["INV-1.pdf"]})
    assert e["sender"] == org_code("acme.com") and "acme" not in str(e).lower() and "INV-1" in e["subject"]


def test_local_only():
    with pytest.raises(ValueError):
        LocalLLM("https://api.example.com")


def test_option_probs_from_first_token():
    top = [{"token": "skip", "logprob": -0.1}, {"token": "keep", "logprob": -2.4}, {"token": "s", "logprob": -0.5}]
    p = option_probs(top, ("skip", "keep"))
    assert p["skip"] > 0.9 and abs(p["skip"] + p["keep"] - 1) < 1e-9
    assert option_probs([], ("yes", "no")) == {"yes": 0.5, "no": 0.5}


def test_rules_baselines():
    assert S.intent_rules({"subject": "Plant A", "own": ["Trailer is full, please schedule a swap"]}) == 1.0
    assert S.intent_rules({"subject": "Plant A", "own": ["Pickup confirmed for Thursday, please schedule"]}) == 0.0
    assert S.invoice_rules({"subject": "Invoice 22 attached", "files": ["INV-22.pdf"]}) == 1.0
    assert S.invoice_rules({"subject": "Pickup Thursday", "files": ["BOL.pdf"]}) == 0.0


def test_summary_prompt_keeps_order_and_caps_emails():
    emails = [{"date": f"2026-12-0{i}", "sender": "org_x", "subject": f"s{i}", "body": "b"} for i in range(1, 10)]
    p = S.summary_prompt(emails)
    assert "s1" not in p and p.index("s2") < p.index("s9")      # last 8, oldest first


def test_metrics():
    assert auc([0.9, 0.8, 0.1], [True, True, False]) == 1.0
    assert prf([True, False, True], [True, False, False]) == (0.5, 1.0, 2 / 3)
    assert facts("PO 4500123 on 12/03 for $1,250") == {"4500123", "12/03", "1,250"}
    rows = [{"mattered": m, "v1": v} for m, v in ((False, "skipped"), (True, "completed"), (False, "skipped"))]
    t, skips, caught = at_most_mattered([0.95, 0.6, 0.9], rows, 0)
    assert (skips, caught) == (2, 2) and t == 0.9


def test_model_client_refuses_unmasked_text():
    llm = LocalLLM()
    with pytest.raises(ValueError):
        llm.choice("sort emails", "From dana@acme.com: trailer full", ("keep", "skip"))
    with pytest.raises(ValueError):
        llm.choice("sort emails", "call me at (555) 214-7788", ("keep", "skip"))


def test_forwarded_headers_masked():
    m = mask_text("From: Dana Ruiz Sent: Monday To: Sam Lee Subject: trailer 5916")
    assert "Dana" not in m and "Sam" not in m and "5916" in m


def test_reversible_masking_round_trip():
    from pipeline.mask import Masker, assert_masked
    mk = Masker()
    t = "Hi Sam, trailer 5916 is full. Call (555) 214-7788 or dana@acme.com. Thanks, Dana Ruiz"
    m = mk.mask(t, "acme.com")
    assert assert_masked(m) == m and "Sam" not in m and "Dana" not in m and "5916" in m
    assert "[NAME_1]" in m and "[NAME_2]" in m and "[PHONE_1]" in m and "[EMAIL_1]" in m
    assert mk.restore(m) == t
    # a model answer that reuses the placeholders comes back with the real values
    assert mk.restore("[NAME_2] asked for a swap of trailer 5916") == "Dana Ruiz asked for a swap of trailer 5916"


def test_same_value_same_placeholder():
    from pipeline.mask import Masker
    mk = Masker()
    a, b = mk.mask("Hi Sam, ok"), mk.mask("Thanks, Sam")
    assert "[NAME_1]" in a and "[NAME_1]" in b and len(mk.table) == 1


def test_mentions_and_split_addresses():
    from pipeline.mask import mask_text, assert_masked, Masker
    t = mask_text("ping @Kathy Fields, mail receiving@acme .com, pickup 12/08 @ 10am")
    assert "Kathy" not in t and "receiving" not in t and "12/08 @ 10am" in t
    assert_masked(t)
    for bad in ("ping @Kathy Fields", "mail receiving@[SENDER_ORG] .com"):
        try:
            assert_masked(bad)
            raise AssertionError("guard let it through: " + bad)
        except ValueError:
            pass
    m = Masker()
    out = m.mask("thanks @Kathy Fields")
    assert "Kathy" not in out and m.restore(out) == "thanks @Kathy Fields"


class _FakeLLM:
    """Stands in for the local model: records every prompt so the test can check it was masked."""
    def __init__(self, p_skip=0.1, p_invoice=0.1, p_new=0.9):
        self.p = {"keep": p_skip, "inv": p_invoice, "new": p_new}
        self.seen = []

    def choice(self, system, user, options):
        from pipeline.llm import Usage
        self.seen.append(user)
        p = {"skip": self.p["keep"], "yes": self.p["inv"], "new": self.p["new"]}[options[0]]
        return {options[0]: p, options[1]: 1 - p}, Usage(ms=1.0)

    def json(self, system, user, schema):
        from pipeline.llm import Usage
        self.seen.append(user)
        return {"active_summary": "[NAME_1] asked for a pickup of trailer 5916"}, Usage(ms=1.0)


def test_graph_masks_before_model_and_restores():
    from pipeline.graph import run_load
    llm = _FakeLLM()
    out = run_load([{"sender": "sam@acme.com", "subject": "pickup", "body": "Hi Kathy, trailer 5916 ready. Thanks, Sam Lee",
                     "files": []}], llm)
    assert out["rows"][0]["route"] == "load: new load request"
    assert all("Kathy" not in u and "acme" not in u for u in llm.seen)
    assert out["summary_restored"]["active_summary"].startswith("Kathy")


def test_graph_skip_stops_early():
    from pipeline.graph import run_load
    llm = _FakeLLM(p_skip=0.99)
    out = run_load([{"sender": "x@y.com", "subject": "newsletter", "body": "sale", "files": []}], llm)
    assert out["rows"][0]["route"] == "skip (noise)" and len(llm.seen) == 1 and out["summary_masked"] == {}


def test_names_after_role_words():
    from pipeline.mask import mask_text, Masker
    t = mask_text("Roadline driver Mike will pick up trailer 5916. Contact Jo Smith or attn: Pat. Ask for Lee at the gate.")
    for gone in ("Mike", "Jo", "Smith", "Pat", "Lee"):
        assert gone not in t, gone
    assert "trailer 5916" in t
    keep = "call Monday, contact Plant A, cc Dispatch, driver will mark the trailer"
    assert mask_text(keep) == keep
    m = Masker()
    out = m.mask("driver Mike Ross at 7am")
    assert "Mike" not in out and m.restore(out) == "driver Mike Ross at 7am"
