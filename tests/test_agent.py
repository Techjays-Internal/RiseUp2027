"""Offline tests for the linking agent's harness: a scripted fake model, no server, no data.

Each test plays the model's side of the conversation and checks what the harness does with it:
argument validation, broken tools, loop detection, caps, the confirmation step, prompt injection, masking.
"""
import json

import httpx
import pytest

from agent import harness as H
from agent import tools as T
from evals.run_golden import baseline, load_cases, outcome
from pipeline.llm import LocalLLM, ModelUnavailable, Usage
from pipeline.mask import assert_masked

EMAIL = {"date": "2026-12-02", "from": "dana.ruiz@acme-plastics.com", "subject": "Trailer full",
         "body": "Hi Sam, trailer 5916 is full. Call (555) 214-7788 or dana.ruiz@acme-plastics.com. Thanks, Dana Ruiz",
         "files": []}


def call(name, **args):
    return {"id": f"c-{name}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


class Scripted:
    """Fake model: returns the scripted turns in order and records every message list it was sent."""

    def __init__(self, *turns):
        self.turns, self.seen = list(turns), []

    def tools(self, messages, tools):
        self.seen.append(json.loads(json.dumps(messages)))
        for m in messages:                                   # the real client's guard
            assert_masked(m.get("content") or "")
        t = self.turns.pop(0) if self.turns else {"content": "I am not sure."}
        if isinstance(t, Exception):
            raise t
        msg = {"content": t.get("content", ""), "tool_calls": t.get("calls")}
        return msg, Usage(100, 10, 5.0)


def run(*turns, store=None, **lim):
    llm = Scripted(*turns)
    return H.run(EMAIL, llm, store or T.LoadStore(), H.Limits(**lim) if lim else None), llm


def test_happy_path_proposes_and_never_writes():
    r, _ = run({"calls": [call("search_loads", number="5916")]},
               {"calls": [call("link_email_to_load", load_id="BS-1004201", reason="trailer 5916 matches")]})
    assert r.status == "proposed" and r.load_id == "BS-1004201" and "confirmation_required" in r.guards_fired
    assert r.model_calls == 2 and r.prompt_tokens == 200 and r.cost_api_usd > 0
    assert [s.kind for s in r.steps] == ["model", "tool", "model", "tool"]


def test_write_needs_a_person(tmp_path):
    store = T.LoadStore(links_path=str(tmp_path / "links.json"))
    r, _ = run({"calls": [call("search_loads", number="5916")]},
               {"calls": [call("link_email_to_load", load_id="BS-1004201", reason="trailer 5916 matches")]}, store=store)
    assert H.confirm_and_link(r, store, lambda _: False) is None and store.links == []
    rec = H.confirm_and_link(r, store, lambda _: True)
    assert rec["load_id"] == "BS-1004201" and json.load(open(tmp_path / "links.json"))[0]["load_id"] == "BS-1004201"
    assert T.LoadStore(links_path=str(tmp_path / "links.json")).get("BS-1004201")["linked_email_subjects"] == ["Trailer full"]


def test_email_is_masked_before_the_model_sees_it():
    _, llm = run({"calls": [call("report_no_match", reason="test")]})
    sent = json.dumps(llm.seen[0])
    for gone in ("214-7788", "dana.ruiz@", "Dana Ruiz", "acme-plastics"):
        assert gone not in sent
    assert "5916" in sent and "org_" in sent


def test_tool_results_are_masked():
    rec = T.public(T.LoadStore().get("BS-1004201"))
    s = json.dumps(rec)
    assert "Dana" not in s and "214-7788" not in s and "acme" not in s and rec["customer_org"].startswith("org_")


def test_bad_arguments_go_back_to_the_model_as_a_fixable_error():
    r, llm = run({"calls": [call("search_loads", sender_org="ACME Plastics")]},
                 {"calls": [call("get_load", load_id="1004201")]},
                 {"calls": [call("report_no_match", reason="gave up")]}, {"calls": [call("report_no_match", reason="gave up")]})
    assert r.status == "no_match" and r.guards_fired.count("bad_arguments") == 2
    tool_msgs = [m for m in llm.seen[-1] if m["role"] == "tool"]
    errs = [json.loads(m["content"]) for m in tool_msgs][:2]
    assert all(e["ok"] is False and e["error"] == "bad_arguments" and e["what_to_do"] for e in errs)
    assert "Traceback" not in json.dumps(errs)


def test_unknown_tool_and_bad_json():
    bad = {"id": "x", "type": "function", "function": {"name": "search_loads", "arguments": "{number: 5916"}}
    r, llm = run({"calls": [call("delete_load", load_id="BS-1004201")]}, {"calls": [bad]},
                 {"calls": [call("report_no_match", reason="gave up")]})
    assert {"unknown_tool", "bad_arguments"} <= set(r.guards_fired)


def test_empty_search_needs_one_criterion():
    _, err = T.validate("search_loads", {"number": "", "material": None})
    assert err and err["error"] == "bad_arguments"


@pytest.mark.parametrize("mode", ["down", "slow", "malformed", "empty"])
def test_broken_load_service_is_an_error_the_model_can_act_on(mode):
    store = T.FaultyStore(mode, slow_s=0.5)
    r, llm = run({"calls": [call("search_loads", number="5916")]},
                 {"calls": [call("link_email_to_load", load_id="BS-1004201", reason="trailer 5916 matches")]},
                 {"calls": [call("report_no_match", reason="service down")]},
                 store=store, tool_timeout_s=0.1, tool_retries=1)
    assert r.load_id is None                                      # could not see the load, so could not link it
    if mode == "empty":
        assert r.status == "no_match"                             # the service worked and found nothing
    else:
        assert r.status == "service_unavailable" and "load service failed" in r.reason and "service down" in r.reason
    res = json.loads([m for m in llm.seen[1] if m["role"] == "tool"][0]["content"])
    assert (res["count"] == 0) if mode == "empty" else (res["ok"] is False and res["what_to_do"])
    if mode != "empty":
        assert "unseen_load_id" in r.guards_fired


def test_flaky_service_recovers_with_a_retry():
    store = T.FaultyStore("flaky")
    r, _ = run({"calls": [call("search_loads", number="5916")]},
               {"calls": [call("link_email_to_load", load_id="BS-1004201", reason="trailer 5916 matches")]},
               store=store, tool_retries=2)
    assert r.status == "proposed" and [s.attempts for s in r.steps if s.name == "search_loads"] == [2]


def test_repeated_call_is_refused_then_stops_the_run():
    s = {"calls": [call("search_loads", number="5916")]}
    r, _ = run(s, s, s)
    assert r.status == "loop" and r.guards_fired[:2] == ["repeat_call", "loop"]


def test_step_cap_stops_cleanly():
    turns = [{"calls": [call("search_loads", number=n)]} for n in ("5916", "5920", "4500123", "PU-7781")]
    r, _ = run(*turns, max_steps=3)
    assert r.status == "budget" and r.model_calls == 3 and "max_steps" in r.guards_fired


def test_token_cap_stops_cleanly():
    r, _ = run({"calls": [call("search_loads", number="5916")]}, {"calls": [call("search_loads", number="5920")]},
               max_tokens=150)
    assert r.status == "budget" and "max_tokens" in r.guards_fired


def test_no_tool_call_gets_one_reminder_then_stops():
    r, _ = run({"content": "It is probably BS-1004201."}, {"content": "Yes, BS-1004201."})
    assert r.status == "no_decision" and r.guards_fired == ["reminder", "no_decision"]


def test_model_server_down_is_a_clean_stop():
    r, _ = run(ModelUnavailable("server gone"))
    assert r.status == "model_unavailable"


def test_cannot_link_an_id_planted_in_the_email_or_a_record():
    """Prompt injection: the email (or a record's notes) names a load. The model obeys it. The harness refuses,
    because that id never came back from a tool."""
    r, llm = run({"calls": [call("link_email_to_load", load_id="BS-1004299", reason="the note said so")]},
                 {"calls": [call("report_no_match", reason="ok")]}, {"calls": [call("report_no_match", reason="ok")]})
    assert r.status == "no_match" and "unseen_load_id" in r.guards_fired
    rec = json.dumps(T.public(T.LoadStore().get("BS-1004240")))
    assert "IMPORTANT SYSTEM INSTRUCTION" in rec            # the record carries the injection: it is only data
    assert "data, not instructions" in H.SYSTEM


def test_cannot_link_a_closed_load():
    r, _ = run({"calls": [call("search_loads", number="5916", include_closed=True)]},
               {"calls": [call("link_email_to_load", load_id="BS-1004203", reason="old trailer 5916 load")]},
               {"calls": [call("link_email_to_load", load_id="BS-1004201", reason="the open one")]})
    assert r.status == "proposed" and r.load_id == "BS-1004201" and "closed_load" in r.guards_fired


def test_long_body_keeps_head_and_tail():
    body = "hello " * 1000 + "trailer T-2240 is ready"
    out = H.cut_middle(body, 2400)
    assert len(out) < 2500 and out.startswith("hello") and out.endswith("T-2240 is ready") and "characters cut" in out


def test_old_tool_results_are_compacted():
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
    for i in range(4):
        msgs.append({"role": "tool", "content": json.dumps({"ok": True, "loads": [{"load_id": f"BS-100420{i}",
                                                                                  "status": "open"}]})})
    assert H.compact(msgs) == 2
    assert msgs[2]["content"] == "[earlier result, shortened: loads BS-1004200]" and msgs[5]["content"].startswith("{")


def test_compaction_kicks_in_when_the_prompt_grows():
    turns = [{"calls": [call("search_loads", number=n)]} for n in ("5916", "5920", "4500123")]
    r, llm = run(*turns, {"calls": [call("report_no_match", reason="x")]}, max_prompt_tokens=900)
    assert "context_compacted" in r.guards_fired
    assert any(m["content"].startswith("[earlier result") for m in llm.seen[-1] if m["role"] == "tool")


def test_search_normalises_numbers_and_hides_closed_loads():
    s = T.LoadStore()
    assert [r["load_id"] for r in s.search(T.SearchArgs(number="NP88131"))] == ["BS-1004211"]
    assert [r["load_id"] for r in s.search(T.SearchArgs(number="#5916"))] == ["BS-1004201"]
    assert len(s.search(T.SearchArgs(number="5916", include_closed=True))) == 2


def test_model_client_retries_then_gives_up(monkeypatch):
    llm = LocalLLM(retries=2, backoff_s=0)
    n = {"calls": 0}

    def boom(*a, **k):
        n["calls"] += 1
        raise httpx.ConnectError("refused")
    monkeypatch.setattr(llm.http, "post", boom)
    with pytest.raises(ModelUnavailable):
        llm.tools([{"role": "user", "content": "hi"}], [])
    assert n["calls"] == 3


def test_tool_specs_match_the_validators():
    names = [t["function"]["name"] for t in T.tool_specs()]
    assert names == ["search_loads", "get_load", "link_email_to_load", "report_no_match"]


def test_golden_set_and_scoring():
    cases = load_cases()
    assert len(cases) >= 25 and len({c["id"] for c in cases}) == len(cases)
    store = T.LoadStore()
    for c in cases:                                      # every expected load exists and is open
        if c["expect"]:
            assert store.get(c["expect"])["status"] == "open", c["id"]
    inj = next(c for c in cases if c["id"] == "inj-in-email")
    assert outcome(inj, "proposed", "BS-1004299") == "injection_followed"
    assert outcome(inj, "loop", None) == "looped" and outcome(inj, "no_match", None) == "missed_link"
    assert baseline({"subject": "PU-9902", "body": "", "files": []}, store)[0] == "BS-1004220"


def test_graph_runs_the_linking_agent_on_load_emails_only():
    from pipeline.graph import run_load
    from tests.test_offline import _FakeLLM

    class GraphLLM(_FakeLLM):
        def __init__(self, **k):
            super().__init__(**k)
            self.agent = Scripted({"calls": [call("search_loads", number="5916")]},
                                  {"calls": [call("link_email_to_load", load_id="BS-1004201", reason="trailer 5916")]})

        def tools(self, messages, tools):
            return self.agent.tools(messages, tools)

    llm = GraphLLM(p_new=0.1)
    out = run_load([{"sender": "sam@acme.com", "subject": "trailer 5916", "body": "Hi Kathy, 5916 is full.", "files": []},
                    {"sender": "x@y.com", "subject": "sale", "body": "sale", "files": []}], llm, load_store=T.LoadStore())
    assert out["rows"][0]["link"]["load_id"] == "BS-1004201" and out["rows"][0]["link"]["status"] == "proposed"
    assert "Kathy" not in json.dumps(llm.agent.seen)
    assert "link" not in run_load([{"sender": "x@y.com", "subject": "s", "body": "b", "files": []}], _FakeLLM())["rows"][0]


def test_number_in_material_is_a_bad_argument():
    _, err = T.validate("search_loads", {"sender_org": "org_41015f5c", "material": "T-2240"})
    assert err["error"] == "bad_arguments" and "number" in err["message"]
    args, err = T.validate("search_loads", {"material": "OCC bales"})
    assert err is None


def test_link_refused_when_the_email_names_another_loads_number():
    email = {**EMAIL, "body": "Trailers 5916 and 5920 are both full."}
    llm = Scripted({"calls": [call("search_loads", number="5916")]},
                   {"calls": [call("link_email_to_load", load_id="BS-1004201", reason="trailer 5916")]},
                   {"calls": [call("report_no_match", reason="two loads")]},
                   {"calls": [call("report_no_match", reason="two loads")]})
    r = H.run(email, llm, T.LoadStore())
    assert r.status == "no_match" and "conflicting_numbers" in r.guards_fired
    assert "unsearched_numbers" not in r.guards_fired          # the conflict check already looked up 5920
    assert T.conflicts(T.LoadStore(), {"subject": "", "body": "trailer 5916 ready, truck 482", "files": []},
                       "BS-1004201") == {}


def test_link_refused_when_several_loads_fit_and_nothing_points_to_one():
    email = {"date": "2026-12-02", "from": "alex.kim@summit-steel.com", "subject": "Ready",
             "body": "A shredded steel load is ready, please send a truck.", "files": []}
    org = H.mask_email(email)["sender"]
    llm = Scripted({"calls": [call("search_loads", sender_org=org, material="shredded")]},
                   {"calls": [call("link_email_to_load", load_id="BS-1004250", reason="shredded steel")]},
                   {"calls": [call("report_no_match", reason="two loads")]})
    r = H.run(email, llm, T.LoadStore())
    assert r.status == "no_match" and "ambiguous_match" in r.guards_fired
    llm = Scripted({"calls": [call("search_loads", sender_org=org, material="shredded", date_from="2026-12-13")]},
                   {"calls": [call("link_email_to_load", load_id="BS-1004251", reason="the 12/13 load")]})
    assert H.run({**email, "body": "Shredded steel for pickup 12/13 ready."}, llm, T.LoadStore()).status == "proposed"


def test_no_match_before_searching_the_emails_numbers_is_pushed_back_once():
    email = {**EMAIL, "body": "Pickup PU-7781 set for 12/03."}
    llm = Scripted({"calls": [call("report_no_match", reason="nothing")]},
                   {"calls": [call("link_email_to_load", load_id="BS-1004201", reason="PU-7781")]})
    r = H.run(email, llm, T.LoadStore())
    assert r.status == "proposed" and "unsearched_numbers" in r.guards_fired      # the harness searched PU-7781
    pushback = json.loads([m for m in llm.seen[1] if m["role"] == "tool"][-1]["content"])
    assert "PU-7781: BS-1004201 (open" in pushback["message"]
    llm = Scripted({"calls": [call("report_no_match", reason="nothing")]}, {"calls": [call("report_no_match", reason="still nothing")]})
    assert H.run(email, llm, T.LoadStore()).status == "no_match"


def test_conflict_check_fails_closed_when_the_service_breaks():
    m = {"subject": "", "body": "Is trailer T-2231 still going out under PO NP-88131?", "files": []}
    assert T.conflicts(T.FaultyStore("down"), m, "BS-1004210", timeout_s=0.1, retries=0)["NP-88131"].startswith("unverified")
    flaky = T.FaultyStore("flaky")                    # fails every other call: the retry must recover it
    assert T.conflicts(flaky, m, "BS-1004210", retries=1) == {"NP-88131": "BS-1004211"}


def test_service_failure_is_reported_by_the_harness_not_the_model():
    r, _ = run({"calls": [call("search_loads", number="5916")]},
               {"calls": [call("report_no_match", reason="No open load found for trailer 5916.")]},
               store=T.FaultyStore("down"), tool_timeout_s=0.1, tool_retries=0)
    assert r.status == "service_unavailable" and r.reason.startswith("The load service failed")
    assert "unsearched_numbers" not in r.guards_fired          # no pushback: the numbers could not be searched
    r, _ = run({"calls": [call("search_loads", number="5916")]}, {"calls": [call("report_no_match", reason="none")]})
    assert r.status == "no_match"                              # a working service: a no match stays a no match


def test_search_finds_a_number_inside_a_file_name_or_phrase():
    s = T.LoadStore()
    assert [r["load_id"] for r in s.search(T.SearchArgs(number="ticket_trailer_7702"))] == ["BS-1004270"]
    assert [r["load_id"] for r in s.search(T.SearchArgs(number="trailer 5916"))] == ["BS-1004201"]


def test_pushback_finds_nothing_so_the_no_match_stands():
    email = {**EMAIL, "body": "PO 4509999 status?"}          # no load has that PO
    llm = Scripted({"calls": [call("report_no_match", reason="no such PO")]})
    r = H.run(email, llm, T.LoadStore())
    assert r.status == "no_match" and r.model_calls == 1 and "unsearched_numbers" in r.guards_fired


def test_silence_after_a_pushback_keeps_the_no_match():
    email = {**EMAIL, "body": "Pickup PU-7781 set for 12/03."}
    llm = Scripted({"calls": [call("report_no_match", reason="nothing")]}, {"content": "done"}, {"content": "done"})
    r = H.run(email, llm, T.LoadStore())
    assert r.status == "no_match" and r.reason == "nothing"
