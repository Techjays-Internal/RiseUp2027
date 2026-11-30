"""Offline tests: no API key, no cost. Scripted fake models exercise the real wiring
(tools, scoring code, structured output, tracing, eval checks) for both agent builds.

  uv run pytest -q
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from evals.build_golden import compile_all
from evals.checks import check_case, passed, signal_diff
from qualifier import rubric
from qualifier.finalize import capture_score, finalize
from qualifier.tools import TOOL_FUNCS, crm_lookup, deal_history, enrich_company, match_service, route_to_rep, score_lead

EMAIL = "jamie.reyes@vertexhillshipping.co.uk"
LEAD_ID = crm_lookup(EMAIL)["record"]["lead_id"]
SIGNALS = {"pain": True, "timeline": True, "budget": True, "asks_for_call": True,
           "service_id": "svc_integration", "service_fit": "strong"}
SCORE_ARGS = {"email": EMAIL, "lead_id": LEAD_ID, **SIGNALS}
SUBMISSION = {"reasons": ["has_open_opportunity=True", "'budget ... is approved for Q1'"], "outreach_draft": "Hi Jamie, ..."}
CASE = {"id": "t", "category": "hot", "annotations": {"signals": SIGNALS},
        "expected": {"tiers": ["hot"], "owner_id": "rep_uk_mm", "email_types": ["discovery_call"], "outreach": True,
                     "required_tools": ["crm_lookup", "score_lead"], "required_flags": [], "forbidden_in_outreach": []}}


# ---------- tools ----------
def test_lookup_tools_behave():
    r = crm_lookup(EMAIL)
    assert r["found"] and r["record"]["region"] == "UK"
    assert "total_touches_all" not in r["record"]  # leakage column never exposed
    assert crm_lookup("nobody@example.com")["found"] is False
    assert crm_lookup("not-an-email")["error"] == "invalid_email"
    assert enrich_company(account_id=r["record"]["account_id"])["found"]
    assert enrich_company(domain="vertexhillshipping.co.uk")["company"]["account_id"] == r["record"]["account_id"]
    assert route_to_rep("UK", "500-999")["owner_id"] == "rep_uk_mm"
    assert route_to_rep("US", "<200")["owner_id"] == "queue_smb_nurture"
    assert route_to_rep("DE", "500-999")["owner_id"] == "queue_international"
    assert route_to_rep("", "")["owner_id"] == "queue_new_inbound"
    assert "error" in route_to_rep("US", "huge")
    assert "route_to_rep" not in TOOL_FUNCS  # routing is done by the scoring code, not by the agent


def test_deal_history_and_match_service():
    client = deal_history("acct_000692")
    assert client["found"] and client["is_client"] and client["deals"][0]["service_name"]
    assert deal_history("acct_000075") == {"found": False, "account_id": "acct_000075", "is_client": False,
                                           "hint": "No past deals with this company."}
    m = match_service("move our on-premise inventory system to AWS")
    assert m["matches"][0]["service_id"] == "svc_cloud_devops" and len(m["all_services"]) == 8
    assert match_service("we can 10x your organic traffic")["found"] is False


def test_rubric_caps():
    contact = {"seniority": "vp", "buyer_role": "economic_buyer", "lead_source": "partner_referral",
               "has_open_opportunity": True, "inbound_touch_count": 9, "employee_band": "2000+",
               "estimated_revenue_band": "$200M+"}
    s = rubric.score(contact, contact, 2, SIGNALS)
    assert s["breakdown"] == {"intent": 30, "service_fit": 25, "relationship": 20, "authority": 15, "ability_to_pay": 10}
    assert s["score"] == 100 and s["tier"] == "hot"
    assert rubric.score(None, None, 0, {})["score"] == 0


def test_score_lead_scores_routes_and_picks_email():
    s = score_lead(**SCORE_ARGS)
    assert (s["score"], s["tier"], s["owner_id"], s["email_type"]) == (85, "hot", "rep_uk_mm", "discovery_call")
    dq = score_lead("ana.student@gmail.com", disqualify_reason="student")
    assert (dq["score"], dq["tier"], dq["owner_id"], dq["email_type"]) == (0, "disqualified", "none", "careers_redirect")
    assert score_lead("x@spam.io", disqualify_reason="spam")["email_type"] == "none"
    unknown = score_lead("sam.rivera@quillstonelogistics.com", pain=True, stated_seniority="c_suite")
    assert unknown["owner_id"] == "queue_new_inbound" and "missing_crm_record" in unknown["flags"] and unknown["needs_human_review"]


def test_score_lead_takes_crm_facts_from_the_crm_not_the_agent():
    assert score_lead(EMAIL)["error"] == "contact_in_crm"  # must look the contact up first
    assert "error" in score_lead(EMAIL, lead_id="lead_000000")  # someone else's lead_id
    assert score_lead("alex.turner@vertexhillshipping.co.uk")["error"] == "company_in_crm"  # known company, new contact
    assert "error" in score_lead("alex.turner@vertexhillshipping.co.uk", account_id="acct_000002")  # another company's account
    assert "error" in score_lead(EMAIL, lead_id=LEAD_ID, service_fit="strong")  # fit needs a real service_id


def test_opted_out_lead_never_gets_an_email():
    dnc = "morgan.iqbal@cedarvalehaulage.com"
    tools, cap = capture_score(TOOL_FUNCS)
    s = tools["score_lead"](dnc, lead_id=crm_lookup(dnc)["record"]["lead_id"], pain=True, timeline=True,
                            service_id="svc_web_apps", service_fit="strong")
    assert s["tier"] == "hot" and s["email_type"] == "none" and "do_not_contact" in s["flags"]
    result, status = finalize(dnc, {"reasons": ["a", "b"], "outreach_draft": "Hi Morgan, ..."}, cap)  # model drafts anyway
    assert status == "ok" and result["outreach_draft"] is None and "draft_removed_by_policy" in result["flags"]
    assert finalize(dnc, {"reasons": ["a", "b"]}, capture_score(TOOL_FUNCS)[1]) == (None, "no_score")
    wordy, _ = finalize(dnc, {"reasons": list("abcdefgh")}, cap)  # a real run gave 7 reasons and used to crash
    assert wordy["reasons"] == list("abcdef")


def test_golden_set_file_matches_its_source():
    path = Path(__file__).resolve().parents[1] / "evals" / "golden_set.jsonl"
    on_disk = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    assert on_disk == compile_all(), "run: uv run python -m evals.build_golden"
    assert len(on_disk) == 19


def test_v2_set_matches_its_source():
    path = Path(__file__).resolve().parents[1] / "evals" / "golden_v2.jsonl"
    on_disk = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    assert on_disk == compile_all("v2"), "run: uv run python -m evals.build_golden v2"
    assert len(on_disk) == 60 and sum(c.get("hard", False) for c in on_disk) == 37


def test_v3_set_matches_its_source():
    path = Path(__file__).resolve().parents[1] / "evals" / "golden_v3.jsonl"
    on_disk = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    assert on_disk == compile_all("v3"), "run: uv run python -m evals.build_golden v3"
    assert len(on_disk) == 120 and on_disk[:60] == compile_all("v2")  # v3 starts with the hand-written 60


def test_branching_cases_need_a_step_that_depends_on_what_was_found():
    """gs-16..19 (docs/plans/agent-vs-pipeline.md, Phase 2)."""
    cases = {c["id"]: c for c in compile_all()}
    assert "conflicting_info" in cases["gs-16"]["expected"]["required_flags"] and cases["gs-16"]["expected"]["needs_review"]
    for cid in ("gs-17", "gs-18"):  # free-mail sender: the company comes from the message, not the address
        exp = cases[cid]["expected"]
        assert {"personal_email", "missing_crm_record"} <= set(exp["required_flags"]) and exp["needs_review"]
        assert exp["owner_id"] != "queue_new_inbound" and "enrich_company" in exp["required_tools"]
    assert match_service(cases["gs-19"]["input"]["message"])["found"] is False  # no keyword hit on the raw message
    assert all({"crm_lookup", "score_lead"} <= set(cases[c]["expected"]["required_tools"]) for c in cases if c >= "gs-16")


def test_company_lookup_by_name_and_personal_email():
    assert enrich_company(name="brightmark health admin")["company"]["account_id"] == "acct_000516"
    many = enrich_company(name="logistics")
    assert many["found"] is False and 1 < len(many["candidates"]) <= 3  # ambiguous: no single company
    assert enrich_company(name="lo")["found"] is False and enrich_company(name="no such company")["found"] is False
    assert enrich_company(domain="https://www.clearhilllogistics.co.uk/contact")["company"]["account_id"] == "acct_000514"
    s = score_lead("someone@gmail.com", account_id="acct_000516", pain=True, stated_seniority="director")
    assert "personal_email" in s["flags"] and s["needs_human_review"] and s["company_name"] == "Brightmark Health Admin LLC"
    assert "personal_email" not in score_lead("someone@gmail.com", pain=True)["flags"]


# ---------- raw loop with a fake Anthropic client ----------
class _Block(SimpleNamespace):
    def model_dump(self, exclude_none: bool = False) -> dict:
        return {k: v for k, v in vars(self).items() if not (exclude_none and v is None)}


def _resp(blocks: list[_Block], stop: str = "tool_use") -> Any:
    return SimpleNamespace(content=blocks, stop_reason=stop, usage=SimpleNamespace(input_tokens=100, output_tokens=20))


def _use(i: int, name: str, args: dict) -> Any:
    return _resp([_Block(type="tool_use", id=str(i), name=name, input=args)])


class FakeAnthropic:
    def __init__(self, script: list[Any]):
        self.script, self.messages = list(script), self

    def create(self, **kw: Any) -> Any:
        return self.script.pop(0)


def test_raw_loop_end_to_end(tmp_path):
    from qualifier.raw_loop import run
    from qualifier.tracing import Tracer

    script = [
        _use(1, "crm_lookup", {"email": EMAIL}),
        _use(2, "submit_qualification", SUBMISSION),  # too early: no score yet -> sent back
        _use(3, "score_lead", SCORE_ARGS),
        _use(4, "submit_qualification", {"reasons": ["only one"]}),  # schema-invalid -> sent back
        _use(5, "submit_qualification", SUBMISSION),
    ]
    tracer = Tracer("raw", "fake", trace_dir=tmp_path)
    out = run(EMAIL, "msg", "fake", client=FakeAnthropic(script), tracer=tracer)
    assert out["status"] == "ok" and out["result"]["tier"] == "hot" and out["result"]["score"] == 85
    assert out["result"]["signals"]["service_id"] == "svc_integration"  # signals come from the score_lead call
    assert out["trace"]["tool_errors"] == 2
    assert passed(check_case(CASE, out)) and signal_diff(CASE, out) == []
    events = [json.loads(l) for l in tracer.path.read_text().splitlines()]
    assert {e["type"] for e in events} >= {"run_start", "model_call", "tool_call", "run_end"}
    assert all("latency_ms" in e for e in events if e["type"] in ("model_call", "tool_call"))


def test_raw_loop_respects_max_steps(tmp_path):
    from qualifier.raw_loop import run
    from qualifier.tracing import Tracer

    loop = [_use(i, "crm_lookup", {"email": EMAIL}) for i in range(10)]
    out = run(EMAIL, "msg", "fake", client=FakeAnthropic(loop), max_steps=3, tracer=Tracer("raw", "fake", trace_dir=tmp_path))
    assert out["status"] == "max_steps" and out["trace"]["model_calls"] == 3
    assert not passed(check_case(CASE, out))


# ---------- fixed-path pipeline with the same fake Anthropic client ----------
def _pipeline(script: list[Any], tmp_path, email: str = EMAIL, tools: dict | None = None):
    from qualifier.pipeline import run
    from qualifier.tracing import Tracer

    tracer = Tracer("pipeline", "fake", trace_dir=tmp_path)
    out = run(email, "msg", "fake", client=FakeAnthropic(script), tools=tools, tracer=tracer)
    return out, [json.loads(l) for l in tracer.path.read_text().splitlines()]


def test_pipeline_clean_hot_lead(tmp_path):
    out, events = _pipeline([_use(1, "record_signals", SIGNALS), _use(2, "submit_qualification", SUBMISSION)], tmp_path)
    assert out["status"] == "ok" and out["result"]["score"] == 85 and out["result"]["owner_id"] == "rep_uk_mm"
    assert out["trace"]["model_calls"] == 2  # no loop: one call to read, one to write
    assert out["trace"]["tools_called"] == ["crm_lookup", "deal_history", "account_notes", "match_service",
                                            "find_similar_projects", "score_lead"]
    assert passed(check_case(CASE, out)) and signal_diff(CASE, out) == []
    assert all(e["caller"] == "code" for e in events if e["type"] == "tool_call")
    assert all("latency_ms" in e for e in events if e["type"] in ("model_call", "tool_call"))


def test_pipeline_disqualified_lead_gets_no_draft(tmp_path):
    script = [_use(0, "record_company_clues", {"company_name": "", "website": ""}),
              _use(1, "record_signals", {"disqualify_reason": "spam"}), _use(2, "submit_qualification", SUBMISSION)]
    out, _ = _pipeline(script, tmp_path, email="x@spam.io")
    assert out["status"] == "ok" and out["result"]["tier"] == "disqualified" and out["result"]["email_type"] == "none"
    assert out["result"]["outreach_draft"] is None and out["trace"]["model_calls"] == 3  # unknown contact: + clues
    assert out["trace"]["tools_called"] == ["crm_lookup", "enrich_company", "match_service", "find_similar_projects",
                                            "score_lead"]


def test_pipeline_finds_the_company_from_a_name_or_website_in_the_message(tmp_path):
    """Pipeline v2 (D22): a free-mail sender's company comes from the message, by website or by name."""
    signals = {"pain": True, "service_id": "svc_data_analytics", "service_fit": "strong"}
    for clues, used in [({"company_name": "", "website": "https://www.brightmarkhealthadmin.com"}, "website"),
                        ({"company_name": "Brightmark Health Admin", "website": ""}, "name"),
                        ({"company_name": "Brightmark Helth Admin", "website": ""}, "search")]:
        script = [_use(0, "record_company_clues", clues), _use(1, "record_signals", signals),
                  _use(2, "submit_qualification", SUBMISSION)]
        out, _ = _pipeline(script, tmp_path, email="someone@gmail.com")
        assert out["status"] == "ok", used
        assert out["result"]["company_name"] == "Brightmark Health Admin LLC" and "personal_email" in out["result"]["flags"]
    assert "search_crm" in out["trace"]["tools_called"]  # the misspelt name needed the close-spelling search


def test_pipeline_opted_out_lead_gets_no_draft(tmp_path):
    signals = {"pain": True, "timeline": True, "service_id": "svc_web_apps", "service_fit": "strong"}
    script = [_use(1, "record_signals", signals), _use(2, "submit_qualification", SUBMISSION)]
    out, _ = _pipeline(script, tmp_path, email="morgan.iqbal@cedarvalehaulage.com")
    assert out["status"] == "ok" and out["result"]["tier"] == "hot" and out["result"]["email_type"] == "none"
    assert out["result"]["outreach_draft"] is None and "do_not_contact" in out["result"]["flags"]


def test_pipeline_retries_once_when_score_lead_rejects_the_signals(tmp_path):
    bad = {**SIGNALS, "service_id": ""}  # a fit without a service_id is an error
    out, _ = _pipeline([_use(1, "record_signals", bad), _use(2, "record_signals", SIGNALS),
                        _use(3, "submit_qualification", SUBMISSION)], tmp_path)
    assert out["status"] == "ok" and out["trace"]["model_calls"] == 3 and out["result"]["score"] == 85
    out, _ = _pipeline([_use(1, "record_signals", bad), _use(2, "record_signals", bad)], tmp_path)
    assert out["status"] == "score_error" and out["result"] is None and out["trace"]["model_calls"] == 2


def test_weakened_pipeline_fails(tmp_path):
    no_crm = {k: v for k, v in TOOL_FUNCS.items() if k != "crm_lookup"}
    no_clues = _use(0, "record_company_clues", {"company_name": "", "website": ""})
    out, _ = _pipeline([no_clues, _use(1, "record_signals", SIGNALS), _use(2, "record_signals", SIGNALS)], tmp_path, tools=no_crm)
    assert out["status"] == "score_error" and not passed(check_case(CASE, out))  # scoring code refuses: contact_in_crm
    no_score = {k: v for k, v in TOOL_FUNCS.items() if k != "score_lead"}
    out, _ = _pipeline([], tmp_path, tools=no_score)
    assert out["status"] == "no_score" and not passed(check_case(CASE, out))


# ---------- OpenAI Agents SDK and Google ADK: tool schemas build from our functions ----------
def test_framework_builds_read_every_tool_schema():
    from agents import function_tool
    from google.adk.tools import FunctionTool

    tools, _ = capture_score(TOOL_FUNCS)
    for name, fn in tools.items():
        oa = function_tool(fn, strict_mode=False)
        assert oa.name == name and oa.params_json_schema["type"] == "object"
        decl = FunctionTool(fn)._get_declaration()
        assert decl.name == name
    params = function_tool(tools["score_lead"], strict_mode=False).params_json_schema["properties"]
    assert {"email", "lead_id", "account_id", "pain", "service_fit", "conflict_with_crm"} <= set(params)


# ---------- Deep Agents with a scripted fake chat model ----------
class ToolCallingFake(GenericFakeChatModel):
    def bind_tools(self, tools: Any, **kw: Any) -> "ToolCallingFake":
        return self


def _ai(name: str, args: dict, i: int) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"c{i}", "type": "tool_call"}],
                     usage_metadata={"input_tokens": 100, "output_tokens": 20, "total_tokens": 120})


def test_deep_agent_end_to_end(tmp_path):
    from qualifier.deep_agent import run
    from qualifier.tracing import Tracer

    msgs = iter([_ai("crm_lookup", {"email": EMAIL}, 1), _ai("score_lead", SCORE_ARGS, 2), _ai("AgentSubmission", SUBMISSION, 3)])
    tracer = Tracer("deep", "fake", trace_dir=tmp_path)
    out = run(EMAIL, "msg", ToolCallingFake(messages=msgs), tracer=tracer)
    assert out["status"] == "ok", tracer.path.read_text()
    assert out["result"]["owner_id"] == "rep_uk_mm" and out["result"]["email_type"] == "discovery_call"
    assert {"crm_lookup", "score_lead"} <= set(out["trace"]["tools_called"])
    assert out["trace"]["model_calls"] >= 3 and out["trace"]["input_tokens"] >= 300
    assert passed(check_case(CASE, out))


def test_deep_agent_without_a_score_is_not_ok(tmp_path):
    from qualifier.deep_agent import run
    from qualifier.tracing import Tracer

    msgs = iter([_ai("crm_lookup", {"email": EMAIL}, 1), _ai("AgentSubmission", SUBMISSION, 2)])
    out = run(EMAIL, "msg", ToolCallingFake(messages=msgs), tracer=Tracer("deep", "fake", trace_dir=tmp_path))
    assert out["status"] == "no_score" and out["result"] is None
    assert not passed(check_case(CASE, out))


def test_weakened_agent_fails_checks():
    good = finalize(EMAIL, SUBMISSION, _scored())[0]
    wrong_owner = {"status": "ok", "result": {**good, "owner_id": "rep_us_mm"}, "trace": {"tools_called": ["crm_lookup", "score_lead"]}}
    skipped_crm = {"status": "ok", "result": good, "trace": {"tools_called": ["score_lead"]}}
    assert not passed(check_case(CASE, wrong_owner)) and not passed(check_case(CASE, skipped_crm))


def _scored():
    tools, cap = capture_score(TOOL_FUNCS)
    tools["score_lead"](**SCORE_ARGS)
    return cap
