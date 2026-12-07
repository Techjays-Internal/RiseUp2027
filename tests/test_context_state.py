"""Week 2 Wednesday: loop guard, context budget, saved state and resume. No model, no network."""

from __future__ import annotations

import json
from dataclasses import replace

import httpx
import openai
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from conftest import decision_args
from invoice_agent import context, tools
from invoice_agent.engines import langgraph_agent
from test_agent_loop import FakeChat, happy_path_script, run_langgraph


def test_repeated_call_is_answered_from_the_earlier_result_then_stopped(monkeypatch, cases, settings):
    case = cases["case-001"]
    same = [("read_invoice", {"path": case["invoice"]})]
    trace = run_langgraph(monkeypatch, [same, same, same], case["invoice"], settings)
    assert trace.status == "loop_detected"
    calls = [s for s in trace.steps if s["type"] == "tool_call"]
    assert [bool(s.get("skipped")) for s in calls] == [False, True]  # 2nd not run again
    assert "already called read_invoice" in calls[1]["error"]
    assert any(s["type"] == "guard" and s["guard"] == "loop" for s in trace.steps)


def test_retrying_a_failed_lookup_is_not_a_loop(monkeypatch, cases, replay, settings):
    _, docs = replay
    case = cases["case-002"]
    script = happy_path_script(case, docs["case-002"])
    script.insert(1, [("get_purchase_order", {"po_number": "PO-24003"})])  # fails: tool down
    broken = replace(settings, faults=(("get_purchase_order", "flaky"),), tool_retries=0)
    trace = run_langgraph(monkeypatch, script, case["invoice"], broken)
    assert trace.status == "completed"  # same PO call again after a failure ran normally


def test_resubmitting_a_refused_decision_stops_the_run(monkeypatch, cases, replay, settings):
    _, docs = replay
    case = cases["case-014"]
    wrong = [("submit_decision", decision_args(docs["case-014"], "APPROVE", [], "V-1014", "PO-24014"))]
    trace = run_langgraph(monkeypatch, [wrong] * 3, case["invoice"], settings)
    assert trace.status == "loop_detected"
    refused = [s for s in trace.steps if s["type"] == "tool_call"]
    assert "same decision that was refused at step 1" in refused[1]["error"]


def _conversation(n_lookups: int):
    msgs = [SystemMessage("system"), HumanMessage("task")]
    big_vendor = {"found": True, "matches": [{"vendor_id": "V-1", "name": "A", "tax_id": "T", "status": "active",
                                              "open_purchase_orders": ["PO-1"], "duplicate_invoices": [],
                                              "address": "x" * 3000}]}
    for i, (name, result) in enumerate([("read_invoice", {"text": "INVOICE " * 300})]
                                       + [("lookup_vendor", big_vendor)] * n_lookups):
        msgs.append(AIMessage(content="", tool_calls=[{"name": name, "args": {}, "id": f"c{i}", "type": "tool_call"}]))
        msgs.append(ToolMessage(content=json.dumps(result), tool_call_id=f"c{i}"))
    return msgs


def test_context_under_budget_is_untouched():
    msgs = _conversation(1)
    view, report = context.fit(msgs, 100_000)
    assert view is msgs and report is None


def test_context_over_budget_shortens_older_results_but_keeps_facts_and_the_invoice():
    msgs = _conversation(4)
    view, report = context.fit(msgs, 2500, keep_recent=1)
    assert report["shortened_results"] == 3 and report["est_tokens_after"] < report["est_tokens_before"]
    assert view[3].content == msgs[3].content            # invoice text kept in full
    assert view[-1].content == msgs[-1].content          # latest result kept in full
    brief = json.loads(view[5].content)
    assert brief["matches"][0]["vendor_id"] == "V-1" and "address" not in brief["matches"][0]
    assert msgs[5].content != view[5].content            # the state itself is not changed


class FlakyChat(FakeChat):
    """Fails on the given call number with a connection error, else follows the script."""

    def __init__(self, script, fail_on):
        super().__init__(script)
        self.fail_on = fail_on

    def invoke(self, messages):
        if self.n + 1 == self.fail_on:
            self.n += 1
            raise openai.APIConnectionError(request=httpx.Request("POST", "http://fake/v1"))
        return super().invoke(messages)


def test_failed_run_resumes_from_its_checkpoint(monkeypatch, tmp_path, cases, replay, settings):
    _, docs = replay
    case = cases["case-002"]
    script = happy_path_script(case, docs["case-002"])
    saved = replace(settings, checkpoint_db=str(tmp_path / "cp.db"), max_retries=0)

    first = FlakyChat(script, fail_on=3)  # model endpoint goes down at the 3rd call
    monkeypatch.setattr(langgraph_agent, "ChatOpenAI", lambda **_: first)
    trace = langgraph_agent.run_agent(case["invoice"], saved)
    assert trace.status == "error" and "resume with: invoice-agent resume" in trace.error
    done_tools = [s["name"] for s in trace.steps if s["type"] == "tool_call"]
    assert done_tools == ["read_invoice", "lookup_vendor"]

    rest = FakeChat(first.script)  # the endpoint is back; the model continues where it stopped
    monkeypatch.setattr(langgraph_agent, "ChatOpenAI", lambda **_: rest)
    resumed = langgraph_agent.resume_agent(trace.run_id, saved)
    assert resumed.status == "completed" and resumed.decision["po_number"] == "PO-24003"
    assert resumed.resumed_from == trace.run_id
    # nothing redone: the resumed run only fetched the PO and submitted
    assert [s["name"] for s in resumed.steps if s["type"] == "tool_call"] == ["get_purchase_order", "submit_decision"]
    # the failed call was step 3 (it counts toward the step cap); the resumed calls are 4 and 5
    assert [s["step"] for s in resumed.steps if s["type"] == "model_call"] == [4, 5]
