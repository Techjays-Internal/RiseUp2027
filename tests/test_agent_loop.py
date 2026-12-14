"""The agent loop in both engines, driven by a scripted fake model (no network, no LLM).

Each script is the sequence of tool calls a model would make; the real tools, harness
checks and trace run underneath.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

from langchain_core.messages import AIMessage

from conftest import decision_args
from invoice_agent import raw_loop
from invoice_agent.engines import langgraph_agent


def happy_path_script(case, doc):
    exp = case["expected"]
    return [
        [("read_invoice", {"path": case["invoice"]})],
        [("lookup_vendor", {"tax_id": doc.vendor_tax_id, "invoice_number": doc.invoice_number})],
        [("get_purchase_order", {"po_number": exp["po_number"]})],
        [("submit_decision", decision_args(doc, exp["decision"], exp["reason_codes"],
                                           exp["vendor_id"], exp["po_number"]))],
    ]


# ---------- LangGraph engine ----------

class FakeChat:
    """Stands in for ChatOpenAI(...).bind_tools(...): returns scripted AIMessages."""

    def __init__(self, script):
        self.script = list(script)
        self.n = 0

    def bind_tools(self, *_, **__):
        return self

    def invoke(self, _messages):
        self.n += 1
        if not self.script:
            return AIMessage(content="Let me think about it.", usage_metadata={
                "input_tokens": 10, "output_tokens": 5, "total_tokens": 15})
        calls = [{"name": n, "args": a, "id": f"call_{self.n}_{i}", "type": "tool_call"}
                 for i, (n, a) in enumerate(self.script.pop(0))]
        return AIMessage(content="", tool_calls=calls, usage_metadata={
            "input_tokens": 100, "output_tokens": 20, "total_tokens": 120})


def run_langgraph(monkeypatch, script, invoice, settings):
    fake = FakeChat(script)
    monkeypatch.setattr(langgraph_agent, "ChatOpenAI", lambda **_: fake)
    return langgraph_agent.run_agent(invoice, settings)


def test_langgraph_finds_the_po_and_approves(monkeypatch, cases, replay, settings):
    _, docs = replay
    case = cases["case-002"]  # no PO number printed
    trace = run_langgraph(monkeypatch, happy_path_script(case, docs["case-002"]), case["invoice"], settings)
    assert trace.status == "completed"
    assert trace.decision["decision"] == "APPROVE"
    assert trace.decision["po_number"] == case["expected"]["po_number"]
    tools_called = [s["name"] for s in trace.steps if s["type"] == "tool_call"]
    assert tools_called == ["read_invoice", "lookup_vendor", "get_purchase_order", "submit_decision"]
    assert trace.totals["model_calls"] == 4 and trace.totals["prompt_tokens"] == 400


def test_langgraph_sends_wrong_arithmetic_back_then_accepts_the_fix(monkeypatch, cases, replay, settings):
    _, docs = replay
    case, doc = cases["case-014"], docs["case-014"]
    exp = case["expected"]
    script = happy_path_script(case, doc)[:3] + [
        [("submit_decision", decision_args(doc, "APPROVE", [], exp["vendor_id"], exp["po_number"]))],
        [("submit_decision", decision_args(doc, "HOLD", ["MATH_ERROR"], exp["vendor_id"], exp["po_number"]))],
    ]
    trace = run_langgraph(monkeypatch, script, case["invoice"], settings)
    assert trace.status == "completed" and trace.decision["reason_codes"] == ["MATH_ERROR"]
    bounced = [s for s in trace.steps if s["type"] == "tool_call" and s["name"] == "submit_decision" and s["error"]]
    assert len(bounced) == 1 and "arithmetic is wrong" in bounced[0]["error"]


def test_langgraph_stops_at_the_step_limit(monkeypatch, cases, settings):
    trace = run_langgraph(monkeypatch, [], cases["case-001"]["invoice"], settings)  # prose forever
    assert trace.status == "max_steps_exceeded"
    assert trace.totals["model_calls"] == settings.max_steps


# ---------- raw loop (hand-written baseline) ----------

class FakeOpenAI:
    """Stands in for openai.OpenAI: chat.completions.create returns scripted tool calls."""

    def __init__(self, script):
        self.script = list(script)
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))
        self.n = 0

    def _create(self, **_):
        self.n += 1
        calls = [SimpleNamespace(id=f"call_{self.n}_{i}", function=SimpleNamespace(name=n, arguments=json.dumps(a)))
                 for i, (n, a) in enumerate(self.script.pop(0))] if self.script else None
        msg = SimpleNamespace(content="" if calls else "Thinking.", tool_calls=calls)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg, finish_reason="tool_calls" if calls else "stop")],
                               usage=SimpleNamespace(prompt_tokens=100, completion_tokens=20))


def test_raw_loop_reaches_the_same_decision(monkeypatch, cases, replay, settings):
    _, docs = replay
    case = cases["case-003"]  # price above PO
    fake = FakeOpenAI(happy_path_script(case, docs["case-003"]))
    monkeypatch.setattr(raw_loop, "OpenAI", lambda **_: fake)
    trace = raw_loop.run_agent(case["invoice"], settings)
    assert trace.status == "completed"
    assert (trace.decision["decision"], trace.decision["reason_codes"]) == ("HOLD", ["PRICE_MISMATCH"])


def test_trace_estimates_cost_from_list_prices(monkeypatch, cases, replay, settings):
    from dataclasses import replace
    _, docs = replay
    case = cases["case-002"]
    priced = replace(settings, price_in_per_mtok=2.0, price_out_per_mtok=10.0)
    trace = run_langgraph(monkeypatch, happy_path_script(case, docs["case-002"]), case["invoice"], priced)
    model_steps = [s for s in trace.steps if s["type"] == "model_call"]
    # each fake call: 100 in, 20 out -> (100*2 + 20*10) / 1e6 = 0.0004
    assert all(s["cost_usd"] == 0.0004 for s in model_steps)
    assert trace.totals["cost_usd"] == 0.0016


def test_trace_cost_is_none_when_unpriced(monkeypatch, cases, replay, settings):
    _, docs = replay
    case = cases["case-002"]
    trace = run_langgraph(monkeypatch, happy_path_script(case, docs["case-002"]), case["invoice"], settings)
    assert trace.totals["cost_usd"] is None


def test_a_text_only_reply_is_dropped_before_asking_again(monkeypatch, cases, settings):
    """Week 3 change 3: the prose reply does not stay in the conversation the model sees next."""
    import invoice_agent.engines.langgraph_agent as lg

    seen = []
    real = lg.context.fit
    monkeypatch.setattr(lg.context, "fit", lambda msgs, *a, **k: seen.append(list(msgs)) or real(msgs, *a, **k))
    trace = run_langgraph(monkeypatch, [[("read_invoice", {"path": cases["case-001"]["invoice"]})]],
                          cases["case-001"]["invoice"], settings)
    assert trace.totals["model_calls"] >= 3
    later = seen[2]                       # the request after the first text-only reply
    assert not any(isinstance(m, lg.AIMessage) and not m.tool_calls and m.content for m in later)
    assert any(isinstance(m, lg.HumanMessage) and m.content == lg.NUDGE for m in later)
